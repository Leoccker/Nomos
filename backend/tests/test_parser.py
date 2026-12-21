import json
from pathlib import Path
import unittest

from nomos.ingestion.parser import parse_page

DATA = Path(__file__).resolve().parents[1] / "data"
MANIFEST = json.loads((DATA / "manifests/constitution.json").read_text(encoding="utf-8"))
RAW = (DATA / "raw" / MANIFEST["source_file"]).read_bytes()


class ConstitutionParserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sections = parse_page(RAW, MANIFEST)

    def test_expected_identifiers_and_revocations(self) -> None:
        for key, items in self.sections.items():
            spec = MANIFEST["norms"][key]
            start, end = spec["base_article_range"]
            expected = {str(number) for number in range(start, end + 1)} | set(spec["suffixed_articles"])
            actual = {article.ref for article in items}
            self.assertEqual(len(items), len(expected))
            self.assertEqual(actual, expected)
            self.assertEqual({article.ref for article in items if article.source_status == "revogado"},
                             set(spec["revoked_articles"]))

    def test_constitution_and_adct_have_distinct_article_urns(self) -> None:
        cf_five = next(item for item in self.sections["cf"] if item.ref == "5")
        adct_five = next(item for item in self.sections["adct"] if item.ref == "5")
        self.assertEqual(cf_five.urn, f"{MANIFEST['norms']['cf']['norm_urn']}!art5")
        self.assertEqual(adct_five.urn, f"{MANIFEST['norms']['adct']['norm_urn']}!art5")
        self.assertIn("Todos são iguais perante a lei", cf_five.text)
        self.assertIn("eleições previstas", adct_five.text)

    def test_emphasized_words_keep_their_spaces_but_not_before_punctuation(self) -> None:
        text = "\n".join(article.text for items in self.sections.values() for article in items)
        article = next(item for item in self.sections["cf"] if item.ref == "212-A")
        self.assertIn("inciso I do caput deste artigo", article.text)
        self.assertNotRegex(text, r"\wcaput|caput[^\W\d_]")
        # "caput</strong>," must not gain a space; one "caput ," is a typo in the plain source text.
        self.assertGreater(text.count("caput,"), 5)
        self.assertEqual(text.count("caput ,"), 1)

    def test_unclosed_paragraph_is_not_lost(self) -> None:
        # The page leaves the <p> of these provisions open; the next <p> used to discard them.
        for norm, ref, text in (("cf", "17", "§ 9º Dos recursos oriundos do Fundo Especial"),
                                ("cf", "149-C", "§ 3º Nas importações efetuadas"),
                                ("cf", "195", "§ 19. A devolução de que trata"),
                                ("adct", "119", "Parágrafo único. Para efeitos do disposto")):
            article = next(item for item in self.sections[norm] if item.ref == ref)
            self.assertIn(text, article.text)

    def test_struck_wording_is_not_selected_as_current_text(self) -> None:
        cf_six = next(item for item in self.sections["cf"] if item.ref == "6")
        self.assertIn("alimentação", cf_six.text)
        self.assertNotIn("o trabalho, o lazer, a segurança", cf_six.text)
        self.assertIn("TÍTULO II", cf_six.heading_path)

    def test_revoked_article_keeps_its_identifier_and_notice(self) -> None:
        revoked = next(item for item in self.sections["adct"] if item.ref == "106")
        self.assertEqual(revoked.source_status, "revogado")
        self.assertIn("Revogado", revoked.text)
        self.assertNotIn("Novo Regime Fiscal", revoked.text)


if __name__ == "__main__":
    unittest.main()
