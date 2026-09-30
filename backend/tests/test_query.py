import unittest

from nomos.retrieval.models import Candidate
from nomos.retrieval.query import article_reference, coverage


class QueryReferenceTests(unittest.TestCase):
    def source(self, norm, article, text):
        return Candidate(id=f"{norm}-{article}", source_type="legislation", source_version_id="1",
                         content_sha256="a" * 64, text=text, label=f"{norm}, Art. {article}",
                         norm=norm, article_ref=article)

    def test_explicit_short_article_has_coverage_only_for_matching_norm(self):
        cf = self.source("cf", "5", "CF/1988, Art. 5 — Todos são iguais perante a lei.")
        adct = self.source("adct", "5", "ADCT, Art. 5 — Regras transitórias.")
        query = "O que diz o artigo 5 da Constituição?"
        self.assertEqual(coverage(query, [cf]), 1.0)
        self.assertEqual(coverage(query, [adct]), 0.0)
        self.assertEqual(coverage(query, []), 0.0)

    def test_article_number_does_not_hide_missing_topic(self):
        cf = self.source("cf", "205", "CF/1988, Art. 205 — A educação é direito de todos.")
        self.assertLess(coverage("O artigo 205 da CF/1988 trata de homicídio?", [cf]), 0.60)

    def test_article_in_case_document_keeps_lexical_coverage(self):
        document = Candidate(id="private", source_type="case_document", source_version_id="1",
                             content_sha256="b" * 64, text="O contrato prevê entrega no artigo 5.",
                             label="Contrato do caso")
        self.assertGreaterEqual(coverage("O que diz o artigo 5 do contrato?", [document]), 0.60)

    def test_reference_keeps_suffix_and_norm(self):
        self.assertEqual(article_reference("Art. 5-A do ADCT"), ("5-A", "adct"))
        self.assertEqual(article_reference("Art. 5º da CF/1988"), ("5", "cf"))

    def test_non_reference_question_still_requires_textual_overlap(self):
        cf = self.source("cf", "5", "Todos são iguais perante a lei.")
        self.assertEqual(coverage("Qual a pena por homicídio?", [cf]), 0.0)


if __name__ == "__main__":
    unittest.main()
