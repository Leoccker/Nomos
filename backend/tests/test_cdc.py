import json
from pathlib import Path
import unittest

from nomos.ingestion.parser import parse_page

DATA = Path(__file__).resolve().parents[1] / "data"
MANIFEST = json.loads((DATA / "manifests/cdc.json").read_text(encoding="utf-8"))
RAW = (DATA / "raw" / MANIFEST["source_file"]).read_bytes()


class CdcParserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.articles = parse_page(RAW, MANIFEST)["cdc"]

    def test_all_identifiers_match_pinned_snapshot(self) -> None:
        expected = {str(n) for n in range(1, 120)} | set(MANIFEST['norms']['cdc']["suffixed_articles"])
        actual = [article.ref for article in self.articles]
        self.assertEqual(len(actual), 130)
        self.assertEqual(len(actual), len(set(actual)))
        self.assertEqual(set(actual), expected)

    def test_article_six_keeps_text_hierarchy_and_stable_urn(self) -> None:
        article = next(item for item in self.articles if item.ref == "6")
        self.assertIn("direitos básicos do consumidor", article.text.lower())
        self.assertIn("CAPÍTULO III", article.heading_path)
        self.assertEqual(article.urn, f"{MANIFEST['norms']['cdc']['norm_urn']}!art6")

    def test_terminal_and_suffixed_articles(self) -> None:
        by_ref = {article.ref: article for article in self.articles}
        self.assertIn("Revogam-se as disposições em contrário", by_ref["119"].text)
        self.assertIn("superendividamento", by_ref["54-A"].text.lower())
        self.assertEqual(by_ref["54-A"].urn, f"{MANIFEST['norms']['cdc']['norm_urn']}!art54a")

    def test_struck_ordinal_sign_is_kept(self) -> None:
        # Planalto marks this one as "§ 1<s>º</s>".
        self.assertIn("\n§ 1º Em se tratando de produto industrial", next(a for a in self.articles if a.ref == "8").text)


if __name__ == "__main__":
    unittest.main()

