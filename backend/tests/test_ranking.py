import unittest
import os
from unittest.mock import patch

from nomos.retrieval.models import Candidate
from nomos.retrieval import ranking


def candidate(identity, article="5", text="Todos são iguais perante a lei.", similarity=None):
    result = Candidate(id=identity, source_type="legislation", source_version_id=article,
                       content_sha256="a" * 64, text=text, label=f"CF/1988, Art. {article}",
                       norm="cf", article_ref=article)
    result.similarity = similarity
    return result


class RankingTests(unittest.TestCase):
    def test_configuration_identity_records_the_retrieval_tiebreak(self):
        self.assertEqual(ranking.RetrievalConfig().identity()["retrieval_tiebreak"], "similarity_then_chunk_id")

    def test_vector_only_hit_survives_lexical_consensus(self):
        expected = candidate("target", "150")
        lexical = [candidate(f"noise-{number}", str(number)) for number in range(1, 8)]
        result = ranking.fuse(lexical, [expected] + lexical,
                              config=ranking.RetrievalConfig(rrf_k=10, vector_weight=3, conjunctive=False))
        self.assertIn("target", [item.id for item in result[:5]])

    def test_tied_scores_follow_similarity_before_the_random_id(self):
        first, second = candidate("z", similarity=0.8), candidate("a", similarity=0.6)
        result = ranking.fuse([second, first], [first, second])
        self.assertEqual(result[0].score, result[1].score)
        self.assertEqual([item.id for item in result], ["z", "a"])

    def test_diversity_keeps_two_distinct_chunks_of_long_article(self):
        chunks = [candidate(f"five-{number}") for number in range(5)]
        others = [candidate("six", "6"), candidate("seven", "7"), candidate("eight", "8")]
        result = ranking.fuse([], chunks + others, config=ranking.RetrievalConfig(article_limit=2))
        self.assertEqual(sum(item.article_ref == "5" for item in result[:5]), 2)
        self.assertEqual(len(result[:5]), 5)

    def test_explicit_article_bonus_is_preserved(self):
        exact = candidate("exact", "205")
        result = ranking.fuse([candidate("lexical")], [candidate("dense")], exact=[exact])
        self.assertEqual(result[0].id, "exact")

    def test_fusion_does_not_mutate_or_accumulate_input_scores(self):
        item = candidate("one")
        first = ranking.fuse([item], [item])
        second = ranking.fuse([item], [item])
        self.assertEqual(first[0].score, second[0].score)
        self.assertEqual(item.score, 0)

    def test_config_rejects_invalid_weights(self):
        for changes in ({"rrf_k": -1}, {"vector_weight": float("nan")},
                        {"article_limit": 0}, {"lexical_threshold": 2}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ranking.RetrievalConfig(**changes)

    def test_public_and_private_lists_keep_independent_ranks(self):
        public = candidate("public")
        private = candidate("private")
        private.source_type = "case_document"
        result = ranking.fuse([public, private], [public, private])
        self.assertEqual(result[0].score, result[1].score)

    def test_explicit_long_article_is_not_truncated_by_diversity(self):
        chunks = [candidate(str(number)) for number in range(5)]
        self.assertEqual(len(ranking.fuse([], chunks, reference=("5", "cf"),
                                         config=ranking.RetrievalConfig(article_limit=2))), 5)

    def test_environment_profiles_are_validated_and_fingerprinted(self):
        with patch.dict(os.environ, {"NOMOS_SEMANTIC_THRESHOLDS": "[]"}, clear=True):
            with self.assertRaises(ValueError):
                ranking.RetrievalConfig.from_env()
        with patch.dict(os.environ, {"NOMOS_SEMANTIC_THRESHOLDS": '{"e5@fixed":{"public":0.9}}'}, clear=True):
            config = ranking.RetrievalConfig.from_env()
        self.assertEqual(config.semantic_thresholds["e5@fixed"]["public"], 0.9)
        self.assertNotEqual(config.identity()["sha256"], ranking.RetrievalConfig().identity()["sha256"])


class SufficiencyTests(unittest.TestCase):
    def gate(self, query, items, **changes):
        config = ranking.RetrievalConfig(**changes)
        return ranking.sufficiency(query, items, model="e5", revision="fixed", scope="public", config=config)

    def test_calibrated_semantic_signal_rescues_doctrinal_vocabulary(self):
        item = candidate("quorum", "60", "A proposta será aprovada por três quintos dos membros.", 0.91)
        result = self.gate("Qual o quórum de aprovação da emenda?", [item],
                           semantic_thresholds={"e5@fixed": {"public": 0.90}}, lexical_floor=0)
        self.assertTrue(result["sufficient"])
        self.assertLess(result["coverage"], 0.6)

    def test_semantic_threshold_is_bound_to_model_revision_and_scope(self):
        item = candidate("one", similarity=0.99)
        for profiles in ({}, {"other@fixed": {"public": 0.8}},
                         {"e5@other": {"public": 0.8}}, {"e5@fixed": {"case": 0.8}}):
            with self.subTest(profiles=profiles):
                self.assertFalse(self.gate("quórum", [item], semantic_thresholds=profiles)["sufficient"])

    def test_missing_explicit_article_cannot_be_rescued_by_similarity(self):
        item = candidate("wrong", "6", similarity=0.99)
        result = self.gate("O que diz o art. 5 da CF?", [item],
                           semantic_thresholds={"e5@fixed": {"public": 0.8}})
        self.assertFalse(result["sufficient"])
        self.assertEqual(result["coverage"], 0)

    def test_gate_uses_five_candidates_actually_sent_to_generator(self):
        items = [candidate(str(number), str(number), "Sem relação.") for number in range(3)]
        items.append(candidate("correct", "60", "quórum aprovação emenda"))
        self.assertTrue(self.gate("quórum aprovação emenda", items)["sufficient"])
        items.insert(3, candidate("other", "7", "Sem relação."))
        items.insert(4, candidate("another", "8", "Sem relação."))
        self.assertFalse(self.gate("quórum aprovação emenda", items)["sufficient"])

    def test_case_document_passes_by_measured_similarity_or_by_words(self):
        def decide(query, similarity, model="gemini-embedding-2", revision="768d", scope="case", extra=()):
            page = candidate("page", text="Batam o ponto no horário e voltem para terminar a contagem.", similarity=similarity)
            page.source_type = "case_document"
            return ranking.sufficiency(query, [page, *extra], model=model, revision=revision, scope=scope,
                                       config=ranking.RetrievalConfig())
        passed = decide("O gerente mandava trabalhar depois da hora?", 0.58)
        self.assertTrue(passed["sufficient"])
        self.assertEqual(passed["semantic_threshold"], 0.58)
        self.assertFalse(decide("O gerente mandava trabalhar depois da hora?", float("inf"))["sufficient"])
        self.assertFalse(decide("O gerente mandava trabalhar depois da hora?", 0.57)["sufficient"])
        self.assertFalse(decide("O gerente mandava trabalhar depois da hora?", float("nan"))["sufficient"])
        # A bare name or number has low similarity, but its words are in the page.
        self.assertTrue(decide("contagem", 0.3)["sufficient"])
        # The threshold belongs to the model it was measured with.
        self.assertFalse(decide("O gerente mandava trabalhar depois da hora?", 0.99, model="e5", revision="fixed")["sufficient"])
        # A weak law next to a good page does not come along, nor lends the page its similarity.
        law = candidate("law", similarity=0.65)
        self.assertEqual(decide("O gerente mandava trabalhar depois da hora?", 0.6, scope="all",
                                extra=[law])["approved_sources"], ["case_document"])
        self.assertFalse(decide("O gerente mandava trabalhar depois da hora?", 0.5, scope="all", extra=[law])["sufficient"])

    def test_empty_or_nonfinite_similarity_never_passes_semantic_gate(self):
        for items in ([], [candidate("one", similarity=float("nan"))]):
            self.assertFalse(self.gate("quórum", items,
                semantic_thresholds={"e5@fixed": {"public": 0.8}})["sufficient"])

    def test_other_article_cannot_supply_semantic_support_for_explicit_article(self):
        exact = candidate("education", "205", "A educação é direito de todos.", 0.3)
        unrelated = candidate("other", "5", "homicídio", 0.99)
        result = self.gate("O artigo 205 da CF trata de homicídio?", [exact, unrelated],
                           semantic_thresholds={"e5@fixed": {"public": 0.8}})
        self.assertFalse(result["sufficient"])

    def test_laws_pass_by_similarity_and_documents_by_words(self):
        def decide(query, *items, model="gemini-embedding-2", revision="768d"):
            result = ranking.sufficiency(query, list(items), model=model, revision=revision, scope="all",
                                         config=ranking.RetrievalConfig())
            return result["sufficient"], result.get("approved_sources")
        near = candidate("near", "121", "Matar alguém", 0.70)
        far = candidate("far", "5", "quórum aprovação emenda", 0.69)
        document = candidate("doc", None, "quórum aprovação emenda", 0.10)
        document.source_type = "case_document"
        question = "quórum aprovação emenda"
        self.assertEqual(decide(question, near), (True, ["legislation"]))
        self.assertEqual(decide(question, far), (False, []))  # shared words are not support for a law
        self.assertEqual(decide(question, far, document), (True, ["case_document"]))
        self.assertEqual(decide("homicídio", near, document), (True, ["legislation"]))
        self.assertEqual(decide(question, document), (True, None))
        self.assertTrue(decide(question, far, model="e5", revision="fixed")[0])  # 0.70 was measured for one model
        # Naming an article still requires that article.
        self.assertFalse(decide("O que diz o art. 5 da CF?", near)[0])
        self.assertTrue(decide("O que diz o art. 5 da CF sobre quórum?", far)[0])


if __name__ == "__main__":
    unittest.main()
