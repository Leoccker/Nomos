from dataclasses import replace
import unittest
from unittest.mock import patch

from nomos.retrieval.models import Candidate
from nomos.retrieval.ranking import RetrievalConfig, sufficiency


def candidate(identity, text, score):
    item = Candidate(identity, "legislation", "version", "hash", text, "CF", norm="cf", article_ref="5")
    item.rerank_score = score
    item.rerank_model = "local"
    item.rerank_revision = "fixed"
    return item


class PassageGateTests(unittest.TestCase):
    def gate(self, items, profiles=None, query="Qual o quórum da emenda?"):
        config = RetrievalConfig(reranker_enabled=True, reranker_thresholds=profiles or {})
        return sufficiency(query, items, model="e5", revision="fixed", scope="public", config=config)

    def test_uncalibrated_reranker_never_uses_lexical_bypass(self):
        self.assertFalse(self.gate([candidate("one", "quórum emenda", 10)])["sufficient"])

    def test_calibrated_quote_can_pass_without_literal_vocabulary(self):
        result = self.gate([candidate("one", "A proposta será aprovada por três quintos dos membros.", 4)],
                           {"local@fixed": {"public": 3}})
        self.assertTrue(result["sufficient"])
        self.assertEqual(result["gate"], "reranker-passage-v1")

    def test_words_in_unrelated_articles_do_not_rescue_low_score(self):
        items = [candidate("one", "quórum", 1), candidate("two", "emenda", 1)]
        self.assertFalse(self.gate(items, {"local@fixed": {"public": 3}})["sufficient"])

    def test_profile_requires_exact_revision_scope_and_finite_score(self):
        for changes in ({"rerank_revision": "other"}, {"rerank_score": float("nan")},
                        {"rerank_score": None}):
            item = replace(candidate("one", "text", 4), **changes)
            self.assertFalse(self.gate([item], {"local@fixed": {"public": 3}})["sufficient"])
        self.assertFalse(self.gate([candidate("one", "text", 4)], {"local@fixed": {"case": 3}})["sufficient"])

    def test_wrong_explicit_article_is_not_rescued(self):
        self.assertFalse(self.gate([candidate("one", "text", 10)], {"local@fixed": {"public": 3}},
                                  "O que diz o artigo 60 da CF?")["sufficient"])

    def test_calibration_score_excludes_unrelated_explicit_article(self):
        matching = replace(candidate("right", "text", 10), article_ref="60")
        unrelated = candidate("wrong", "text", 20)
        result = self.gate([matching, unrelated], query="Artigo 60 da CF")
        self.assertEqual(result["reranker_score"], 10)

    def test_each_scope_requires_its_own_profile(self):
        item = candidate("one", "text", 4)
        for scope in ("public", "case", "all"):
            config = RetrievalConfig(reranker_enabled=True, reranker_thresholds={"local@fixed": {scope: 3}})
            for requested in ("public", "case", "all"):
                result = sufficiency("query", [item], model="e5", revision="fixed", scope=requested, config=config)
                self.assertEqual(result["sufficient"], requested == scope)


class RerankingTests(unittest.TestCase):
    def test_remote_endpoint_is_rejected_before_sending_passages(self):
        import os
        from nomos.retrieval.reranker import score_passages
        for url in ("https://example.com", "http://reranker.evil:8002", "http://user:secret@reranker:8002"):
            with patch.dict(os.environ, {"NOMOS_RERANKER_URL": url}), \
                 patch("nomos.retrieval.reranker.httpx.Client") as client, self.assertRaises(ValueError):
                score_passages("private question", ["private passage"])
            client.assert_not_called()

    def test_client_rejects_identity_changes_between_batches(self):
        import httpx
        from nomos.retrieval.reranker import score_passages
        revisions = iter(["first", "second"])
        def response(request):
            return httpx.Response(200, json={"model": "local", "revision": next(revisions), "scores": [1] * 16})
        client = httpx.Client(transport=httpx.MockTransport(response))
        with patch("nomos.retrieval.reranker.httpx.Client", return_value=client), self.assertRaises(ValueError):
            score_passages("query", ["passage"] * 32)

    def test_gemini_scores_follow_ids_and_reject_incomplete_answers(self):
        import json, os
        import httpx
        from nomos.retrieval.reranker import GEMINI_REVISION, score_passages
        answers = iter([[{"id": 1, "nota": 2}, {"id": 0, "nota": 9}], [{"id": 0, "nota": 9}]])
        def response(request):
            text = json.dumps({"notas": next(answers)})
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})
        real = httpx.Client
        env = {"NOMOS_RERANKER_PROVIDER": "gemini", "NOMOS_HOSTED_EGRESS_APPROVED": "true", "GEMINI_API_KEY": "k"}
        with patch.dict(os.environ, env), patch("nomos.retrieval.reranker.httpx.Client",
                                                side_effect=lambda **_: real(transport=httpx.MockTransport(response))):
            scores = score_passages("q", ["a", "b"])
            self.assertEqual((scores.revision, scores.values), (GEMINI_REVISION, [9, 2]))
            with self.assertRaises(ValueError):
                score_passages("q", ["a", "b"])
        with patch.dict(os.environ, {**env, "NOMOS_HOSTED_EGRESS_APPROVED": "false"}), self.assertRaises(RuntimeError):
            score_passages("q", ["a"])

    def test_only_actual_quote_menu_is_scored_and_inputs_are_not_mutated(self):
        from nomos.retrieval.reranker import Scores, rerank
        items = [candidate("first", "A educação é direito de todos e dever do Estado e da família.", 0),
                 candidate("second", "A proposta será aprovada por três quintos dos membros de cada Casa.", 0)]
        with patch("nomos.retrieval.reranker.score_passages", return_value=Scores("local", "fixed", [1, 4])) as scorer:
            result = rerank("Qual o quórum?", items)
        self.assertEqual(result[0].id, "second")
        self.assertEqual(result[0].rerank_score, 4)
        self.assertEqual(items[1].rerank_score, 0)
        self.assertEqual(scorer.call_args.args[1], [item.text for item in items])

    def test_empty_menu_cannot_supply_support(self):
        from nomos.retrieval.reranker import rerank
        with patch("nomos.retrieval.reranker.score_passages") as scorer:
            result = rerank("pergunta", [candidate("short", "Texto curto", 10)])
        scorer.assert_not_called()
        self.assertIsNone(result[0].rerank_score)

    def test_explicit_article_priority_and_deterministic_ties(self):
        from nomos.retrieval.reranker import Scores, rerank
        text = "A educação é direito de todos e dever do Estado e da família."
        items = [replace(candidate("b", text, 0), article_ref="60"), candidate("a", text, 0)]
        with patch("nomos.retrieval.reranker.score_passages", return_value=Scores("local", "fixed", [1, 9])):
            result = rerank("Artigo 60 da CF", items)
        self.assertEqual(result[0].id, "b")

    def test_invalid_scores_are_rejected(self):
        from nomos.retrieval.reranker import Scores
        for scores in ([float("nan")], [True], ["4"]):
            with self.assertRaises(ValueError):
                Scores("local", "fixed", scores)


class CalibrationTests(unittest.TestCase):
    def test_tied_calibration_errors_choose_least_restrictive_safe_threshold(self):
        import math
        from nomos.retrieval.reranker_evaluate import choose_threshold
        self.assertEqual(choose_threshold([(True, 7), (True, -3), (False, -0.2)]), math.nextafter(-0.2, math.inf))

    def test_threshold_prioritizes_rejecting_legal_negatives_over_recall(self):
        from nomos.retrieval.reranker_evaluate import choose_threshold
        threshold = choose_threshold([(True, 4), (True, 2), (False, 3)])
        self.assertGreater(threshold, 3)
        self.assertLessEqual(threshold, 4)

    def test_missing_negative_calibration_is_rejected(self):
        from nomos.retrieval.reranker_evaluate import choose_threshold
        with self.assertRaises(ValueError):
            choose_threshold([(True, 4)])


if __name__ == "__main__":
    unittest.main()
