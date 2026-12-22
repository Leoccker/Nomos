"""CP, CPC, CC and CLT: each page spells its articles in its own way."""

from datetime import date
import json
import unittest

from nomos.ingestion.norms import DATA, article_label, manifest_paths, norms
from nomos.ingestion.parser import parse_page, parse_section, validate
from nomos.ingestion.planalto import broken_anchors


class CodesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.laws = {}
        for path in manifest_paths():
            manifest = json.loads(path.read_text(encoding="utf-8"))
            cls.laws |= validate((DATA / "raw" / manifest["source_file"]).read_bytes(), manifest)

    def article(self, law, ref):
        return next(item for item in self.laws[law] if item.ref == ref)

    def test_no_article_number_is_skipped(self):
        for law, last in (("cp", 361), ("cpc", 1072), ("cc", 2046), ("clt", 922), ("cdc", 119)):
            numbers = {int(item.ref.split("-")[0]) for item in self.laws[law]}
            self.assertEqual(numbers, set(range(1, last + 1)), law)

    def test_every_expected_answer_is_literal_text(self):
        self.assertEqual(broken_anchors(self.laws, DATA), [])

    def test_transition_points_to_literal_text(self):
        rules = [(key, norm.transition) for key, norm in norms().items() if norm.transition]
        self.assertTrue(rules)
        for key, rule in rules:
            self.assertIn(rule["passage"], self.article(rule["norm"], rule["article_ref"]).text)
            self.assertIn(f"a partir de {date.fromisoformat(rule['until']):%d/%m/%Y}", rule["notice"])
            rule_text = self.article(key, rule["rule"]).text
            self.assertIn("42 (quarenta e duas) horas semanais", rule_text)
            self.assertIn(rule["in_force"], rule["notice"])
            self.assertIn("1 (um) ano", rule_text)

    def test_missing_annex_heading_refuses_the_page(self):
        manifest = json.loads((DATA / "manifests/clt.json").read_text(encoding="utf-8"))
        manifest["norms"]["clt"]["ends_before"] = "TÍTULO QUE SUMIU"
        with self.assertRaisesRegex(ValueError, "TÍTULO QUE SUMIU"):
            parse_page((DATA / "raw" / manifest["source_file"]).read_bytes(), manifest)

    def test_odd_spellings(self):
        for law, ref, text in (("cc", "1338", "Resolvendo o condômino alugar"), ("cc", "1337", "não cumpre reiteradamente"),
                               ("cc", "1636", "contrai novas núpcias"), ("cc", "1992", "sonegar bens da herança"),
                               ("cp", "107", "Extingue-se a punibilidade"), ("cp", "359-M-A", "mesmo contexto"),
                               ("clt", "154", "A observância, em todos os locais"), ("clt", "528", "perturbem o funcionamento"),
                               ("clt", "922", "O disposto no art. 301"), ("clt", "1", "Esta Consolidação estatui")):
            self.assertIn(text, self.article(law, ref).text, (law, ref))

    def test_title_goes_with_its_own_article(self):
        self.assertTrue(self.article("cp", "121-A").text.startswith("Feminicídio"))
        self.assertTrue(self.article("cp", "121").text.endswith("(Revogado pela Lei nº 14.994, de 2024)"))
        self.assertTrue(self.article("cp", "218-B").text.startswith("Favorecimento da prostituição"))
        # A title inside the article stays where it is.
        self.assertIn("\nHomicídio qualificado\n§ 2°", self.article("cp", "121").text)
        # An unfinished sentence is not the next article's title.
        self.assertTrue(self.article("clt", "768").text.startswith("Art. 768"))

    def test_article_reduced_to_a_revocation_note_is_revoked(self):
        for law, ref in (("cc", "757"), ("cc", "1625"), ("cp", "187"), ("cp", "196"), ("clt", "567"), ("clt", "686"), ("cpc", "945")):
            self.assertEqual(self.article(law, ref).source_status, "revogado", (law, ref))
        for law, ref in (("cp", "121"), ("cp", "171"), ("cp", "186"), ("cc", "206"), ("clt", "790-B")):
            self.assertEqual(self.article(law, ref).source_status, "texto_consolidado", (law, ref))

    def test_hierarchy_has_part_book_and_names(self):
        self.assertEqual(self.article("cp", "121-A").heading_path,
                         "Código Penal › PARTE ESPECIAL › TÍTULO I DOS CRIMES CONTRA A PESSOA › CAPÍTULO I DOS CRIMES CONTRA A VIDA")
        self.assertEqual(self.article("cpc", "1").heading_path,
                         "Código de Processo Civil › PARTE GERAL › LIVRO I DAS NORMAS PROCESSUAIS CIVIS › TÍTULO ÚNICO DAS NORMAS "
                         "FUNDAMENTAIS E DA APLICAÇÃO DAS NORMAS PROCESSUAIS › CAPÍTULO I DAS NORMAS FUNDAMENTAIS DO PROCESSO CIVIL")
        self.assertIn("ESTADO DEMOCRÁTICO", self.article("cp", "359-I").heading_path)  # "ESTADO<br>DEMOCRÁTICO"
        self.assertTrue(self.article("cc", "1694").heading_path.endswith("SUBTÍTULO III Dos Alimentos"))

    def test_clt_leaves_out_the_decree_and_the_annex(self):
        self.assertNotIn("GRUPO", self.article("clt", "922").text)
        self.assertNotIn("Fica aprovada", self.article("clt", "1").text)

    def test_new_book_clears_the_lower_levels(self):
        paragraphs = [(line, line) for line in ("LIVRO I", "Das Pessoas", "CAPÍTULO I", "Do Início", "Art. 1º Um.",
                                                "LIVRO II", "Dos Bens", "Art. 2º Dois.")]
        self.assertEqual([item.heading_path for item in parse_section(paragraphs, "u", "Lei")],
                         ["Lei › LIVRO I Das Pessoas › CAPÍTULO I Do Início", "Lei › LIVRO II Dos Bens"])

    def test_label_is_written_as_the_law_writes_it(self):
        self.assertEqual([article_label(norms()["cc"], ref) for ref in ("5", "1358-A", "2046")],
                         ["CC, Art. 5", "CC, Art. 1.358-A", "CC, Art. 2.046"])


if __name__ == "__main__":
    unittest.main()
