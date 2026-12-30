"""Each page of the Planalto spells its articles in its own way."""

from dataclasses import replace
from datetime import date
import json
import unittest
from unittest.mock import patch
from unicodedata import is_normalized

from nomos.ingestion.norms import DATA, article_label, manifest_paths, norms
from nomos.ingestion.parser import Paragraphs, parse_page, parse_section, validate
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
        for law, last in (("cp", 361), ("cpc", 1072), ("cc", 2046), ("clt", 922), ("cdc", 119), ("lgpd", 65),
                          ("l8213", 156), ("loas", 42), ("dl911", 9), ("l9514", 42), ("l9099", 97), ("l8245", 90),
                          ("l11340", 46), ("eca", 267), ("l5478", 29), ("l10741", 118), ("ctn", 218), ("l6830", 42), ("l11343", 75),
                          ("lep", 204), ("l7716", 22), ("l11101", 201)):
            numbers = {int(item.ref.split("-")[0]) for item in self.laws[law]}
            self.assertEqual(numbers, set(range(1, last + 1)), law)
        # The page of the CPP does not even mention these two, revoked in 2003 and 1969.
        self.assertEqual(set(range(1, 812)) - {int(item.ref.split("-")[0]) for item in self.laws["cpp"]}, {194, 611})

    def test_every_expected_answer_is_literal_text(self):
        self.assertEqual(broken_anchors(self.laws, DATA), [])

    def test_transition_points_to_literal_text(self):
        rules = [(key, norm.transition) for key, norm in norms().items() if norm.transition]
        self.assertTrue(rules)
        for key, rule in rules:
            self.assertIn(rule["passage"], self.article(rule["norm"], rule["article_ref"]).text)
            self.assertIn(f"a partir de {date.fromisoformat(rule['until']):%d/%m/%Y}", rule["notice"])
            self.assertIn(rule["in_force"], rule["notice"])
            self.assertIn(rule["in_force"], self.article(key, rule["rule"]).text)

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

    def test_spellings_of_the_first_batch_of_laws(self):
        lines = ("Art. 5º - A todo trabalho de igual valor.", "Art. 6o Um.", "Art. 6o-A. Dois.", "Art. 6º-F Três.",
                 "Art. 5 7. (VETADO).", "Art. 131.O Ministro poderá.", "Art. 144. a Art. 147. (Revogado pela Lei nº 1, de 2001)",
                 "Art. 561. e Art. 562. (Revogado pela Lei nº 1, de 2001)", "Art. 632. (Revogado pela Lei nº 1, de 2001):")
        found = {item.ref: item.source_status for item in parse_section([(line, line) for line in lines], "u", "Lei")}
        revoked = {"144", "145", "146", "147", "561", "562", "632"}
        self.assertEqual(found, {ref: "texto_consolidado" for ref in ("5", "6", "6-A", "6-F", "57", "131")}
                         | dict.fromkeys(revoked, "revogado"))

    def test_revoked_article_that_came_back_is_in_force(self):
        self.assertIn("Se mais vantajoso", self.article("l8213", "122").text)

    def test_lapsed_provisional_measure_is_not_the_current_text(self):
        # The "compilado" page of this law still had the wording of MP 1.355/2026 and lacked art. 124-G.
        self.assertIn("até o limite de 45%", self.article("l8213", "115").text)
        self.assertIn("proteção", self.article("l8213", "124-G").text.casefold())

    def test_title_and_heading_in_two_paragraphs(self):
        self.assertTrue(self.article("cpp", "3-A").text.startswith("Juiz das Garantias\n(Incluído"))
        self.assertNotIn("Garantias", self.article("cpp", "3").text)
        self.assertTrue(self.article("cpp", "524").heading_path.endswith("DOS CRIMES CONTRA A PROPRIEDADE IMATERIAL"))
        self.assertTrue(self.article("cpp", "524").text.startswith("Art. 524"))

    def test_pair_of_revoked_articles_is_not_a_range(self):
        note = "(Revogados pela Lei nº 1, de 2001)"
        for text, refs in ((f"Art. 10. e Art. 15. {note}", ["10", "15"]), (f"Art. 10. a Art. 12. {note}", ["10", "11", "12"])):
            self.assertEqual([item.ref for item in parse_section([(text, text)], "u", "Lei")], refs)

    def test_only_the_next_paragraph_continues_a_heading(self):
        lines = ("CAPÍTULO I", "DO PROCESSO", "DOS CRIMES", "Uma nota.", "OUTRO TEXTO", "Art. 1º Um.")
        article, = parse_section([(line, line) for line in lines], "u", "Lei", wrapped_headings=True)
        self.assertEqual(article.heading_path, "Lei › CAPÍTULO I DO PROCESSO DOS CRIMES")

    def test_quoted_article_of_another_law_does_not_end_this_one(self):
        self.assertIn("não suspende a execução da ordem de prisão", self.article("l5478", "19").text)
        lines = [(line, line) for line in ("Art. 1º Um.", "Art. 921. De outra lei.", "§ 1º Dois.", "Art. 2º Três.")]
        self.assertEqual([item.ref for item in parse_section(lines, "u", "Lei", quoted_articles=("921",))], ["1", "2"])

    def test_headings_outside_paragraphs_and_with_combining_accents(self):
        self.assertTrue(self.article("l11343", "33").heading_path.endswith("CAPÍTULO II DOS CRIMES"))
        self.assertIn("(VETADO)", self.article("l11343", "65-A").text)
        self.assertIn("Seção IV-B Da Consolidação", self.article("l11101", "69-G").heading_path)
        for law, articles in self.laws.items():
            for item in articles:
                self.assertTrue(is_normalized("NFC", item.text + item.heading_path), (law, item.ref))
        page = Paragraphs()
        page.feed("<p>Art. 1º Um.<h4>CAPÍTULO I</h4><h5>Art. 2º Dois.</h5>")
        self.assertEqual([whole for whole, _ in page.paragraphs], ["Art. 1º Um.", "CAPÍTULO I", "Art. 2º Dois."])

    def test_omitted_articles_are_exactly_the_ones_in_the_manifest(self):
        path = next(path for path in manifest_paths() if path.stem == "cpp")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        raw = (DATA / "raw" / manifest["source_file"]).read_bytes()
        cpp = self.laws["cpp"]
        back = replace(self.article("cpp", "195"), ref="194")
        for articles in (cpp + [back], [item for item in cpp if item.ref != "195"]):
            with patch("nomos.ingestion.parser.parse_page", return_value={"cpp": articles}), self.assertRaises(ValueError):
                validate(raw, manifest)

    def test_signatures_are_not_part_of_the_last_article(self):
        self.assertNotIn("Brasília", self.article("lgpd", "65").text)
        self.assertNotIn("Rio de Janeiro", self.article("cpp", "811").text)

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
