import unittest

from nomos.retrieval import contextual
from nomos.retrieval.contextual import best_legal_clause, case_context_intent, extractive_case_claims, focus_queries, focus_query, legal_case_overlap
from nomos.retrieval.models import Candidate


def candidate(id, text, source_type="case_document"):
    return Candidate(id=id, source_type=source_type, source_version_id="v1", content_sha256="a" * 64,
                     text=text, label=f"{id}, p. 1")


class ContextualCaseTests(unittest.TestCase):
    def test_only_generic_case_references_get_contextual_handling(self):
        self.assertEqual(case_context_intent("explique o caso"), "summary")
        self.assertEqual(case_context_intent("o que a constituição fala sobre esse caso?"), "legal")
        self.assertIsNone(case_context_intent("A Constituição fala sobre homicídio neste caso?"))
        self.assertIsNone(case_context_intent("Qual a pena por homicídio?"))

    def test_short_penalty_question_uses_current_case_context(self):
        self.assertEqual(case_context_intent("Qual a pena?"), "penalty")
        self.assertEqual(case_context_intent("Qual a pena neste caso?"), "penalty")
        self.assertIsNone(case_context_intent("Qual a pena para racismo?"))
        self.assertIsNone(case_context_intent("Qual a pena por homicídio?"))

    def test_direct_penalty_law_claim_survives_without_analysis_paragraph(self):
        self.assertTrue(hasattr(contextual, "contextual_claims_supported"))
        document = candidate("pedido", "Há denúncia de possível racismo ainda não apurada.")
        law = candidate("cf5", "A prática do racismo está sujeita à pena de reclusão.", "legislation")
        self.assertTrue(contextual.contextual_claims_supported("penalty", [document, law],
                         [{"kind": "law", "text": "A Constituição prevê reclusão."}]))
        self.assertFalse(contextual.contextual_claims_supported("penalty", [document, law],
                          [{"kind": "fact", "text": "Houve denúncia."}]))
        self.assertFalse(contextual.contextual_claims_supported("summary", [document, law],
                          [{"kind": "law", "text": "A Constituição prevê reclusão."}]))

    def test_penalty_focus_uses_alleged_conduct_over_general_case_background(self):
        docs = [candidate("pedido", "A associação pediu acesso ao relatório de informações da escola pública.\n"
                          "A associação relatou possível racismo na recusa de matrícula de aluna por motivo de cor. "
                          "Perguntou qual pena ou reclusão caberia caso a denúncia fosse confirmada."),
                candidate("resposta", "A secretaria chamou o relatório de material interno e negou a cópia.")]
        self.assertTrue(hasattr(contextual, "penalty_focus_query"))
        self.assertIn("racismo", contextual.penalty_focus_query(docs).casefold())
        self.assertIn("matrícula", contextual.penalty_focus_query(docs).casefold())

    def test_extracts_current_case_quotes_without_model(self):
        docs = [candidate("pedido", "A associação solicitou o relatório de acessibilidade da escola pública."),
                candidate("resposta", "A Secretaria concluiu o relatório em setembro. "
                          "A cópia integral não foi fornecida por ser considerada material interno.")]
        claims = extractive_case_claims(docs)
        self.assertEqual(len(claims), 3)
        self.assertTrue(all(claim["text"] in next(doc.text for doc in docs if doc.id == claim["evidence_id"])
                            for claim in claims))

    def test_splits_distinct_constitutional_concepts(self):
        docs = [candidate("memo", "Verificar o direito de receber informações dos órgãos públicos e o princípio da publicidade administrativa.")]
        self.assertEqual(focus_queries(docs), [
            "Verificar o direito de receber informações dos órgãos públicos",
            "o princípio da publicidade administrativa",
        ])

    def test_reranks_a_matching_article_above_peripheral_results(self):
        clause = "receber informações dos órgãos públicos"
        peripheral = candidate("other", "O órgão público deve receber reclamações.", "legislation")
        matching = candidate("cf5", "Todos têm direito a receber dos órgãos públicos informações.", "legislation")
        peripheral.score, matching.score = 0.05, 0.02
        self.assertIs(best_legal_clause(clause, [peripheral, matching]), matching)

    def test_related_administrative_terms_find_publicity_article(self):
        clause = "princípio da publicidade administrativa"
        law = candidate("cf37", "A administração pública obedecerá aos princípios de publicidade e eficiência.",
                        "legislation")
        self.assertIs(best_legal_clause(clause, [law]), law)

    def test_legal_query_needs_topical_overlap(self):
        docs = [candidate("pedido", "A associação pediu informações dos órgãos públicos e acesso ao relatório.")]
        law = [candidate("cf5", "Todos têm direito a receber dos órgãos públicos informações de interesse particular.",
                         "legislation")]
        unrelated = [candidate("cf97", "A justiça militar terá regras para seus membros.", "legislation")]
        self.assertTrue(legal_case_overlap(docs, law))
        self.assertFalse(legal_case_overlap(docs, unrelated))
        self.assertIn("informações", focus_query(docs))


if __name__ == "__main__":
    unittest.main()
