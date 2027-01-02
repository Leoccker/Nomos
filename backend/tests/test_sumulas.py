"""The súmulas are kept by hand in one file; a mistyped title must never become a wrong text or status."""

import json
import unittest

from nomos.ingestion.norms import DATA, article_label, norms
from nomos.ingestion.parser import parse_page, validate
from nomos.ingestion.stj import page

MANIFEST = json.loads((DATA / "manifests/sv.json").read_text(encoding="utf-8"))


def parse(*blocks):
    return parse_page("".join(f"<h4>{title}</h4><p>{text}</p>" for title, text in blocks).encode(), MANIFEST)["sv"]


class SumulasTests(unittest.TestCase):
    def test_cancelled_sumula_says_so_in_its_own_text(self):
        # Its wording does not change, so a case that saved it would not notice the cancellation otherwise.
        valid, cancelled = parse(("Súmula Vinculante 1", "Um."), ("Súmula Vinculante 2 (cancelada)", "Dois."))
        self.assertEqual((valid.ref, valid.text, valid.source_status), ("1", "Um.", "texto_consolidado"))
        self.assertEqual((cancelled.text, cancelled.source_status), ("Súmula Vinculante 2 (cancelada)\nDois.", "revogado"))

    def test_unknown_titles_are_refused(self):
        for title in ("Súmula Vinculante 2 (suspensa)", "Súmula Vinculante dois", "Sumula Vinculante 2"):
            with self.assertRaises(ValueError, msg=title):
                parse(("Súmula Vinculante 1", "Um."), (title, "Dois."))

    def test_sumula_without_wording_and_loose_text_are_refused(self):
        for page in ("<h4>Súmula Vinculante 1</h4><h4>Súmula Vinculante 2</h4><p>Dois.</p>",
                     "<h4>Súmula Vinculante 1 (cancelada)</h4>", "<p>Solto.</p><h4>Súmula Vinculante 1</h4><p>Um.</p>"):
            with self.assertRaises(ValueError, msg=page):
                parse_page(page.encode(), MANIFEST)

    def test_pinned_snapshot(self):
        items = {item.ref: item for item in validate((DATA / "raw" / MANIFEST["source_file"]).read_bytes(), MANIFEST)["sv"]}
        self.assertEqual(set(items), {str(number) for number in range(1, 64)} - {"30"})  # 30 was never published
        self.assertEqual([ref for ref, item in items.items() if item.source_status == "revogado"], ["9"])
        self.assertIn("uso de algemas", items["11"].text)
        self.assertEqual(article_label(norms()["sv"], "11"), "STF, Súmula Vinculante 11")

    def test_pinned_stj_snapshot(self):
        manifest = json.loads((DATA / "manifests/stj.json").read_text(encoding="utf-8"))
        items = {item.ref: item for item in validate((DATA / "raw" / manifest["source_file"]).read_bytes(), manifest)["stj"]}
        self.assertEqual(set(items), {str(number) for number in range(1, 677)})
        self.assertTrue(items["7"].text.startswith("A pretensão de simples reexame de prova não enseja recurso especial."))
        self.assertEqual((items["603"].source_status, items["357"].source_status, items["630"].source_status),
                         ("revogado", "revogado", "texto_consolidado"))
        self.assertEqual(article_label(norms()["stj"], "7"), "STJ, Súmula 7")

    def test_stj_pdf_text(self):
        entry = "● SÚMULA {} VEJA MAIS\n\n   {}\n"
        changed = ("Texto novo do estado-\n   membro. (TERCEIRA SEÇÃO, julgado em 10/9/2025, DJEN de 2/12/2025) SÚMULA REVISADA: A Seção "
                   "deliberou pela\n REVISÃO.\n\nscon.stj.jus.br/SCON/sumstj/    93\n REDAÇÃO ANTERIOR: Texto velho. (SÚMULA 2, TERCEIRA SEÇÃO, julgado em 1/1/2019)")
        first = entry.format("1 (SÚMULA CANCELADA)", "Um. (SÚMULA 1, CORTE ESPECIAL, julgado em 1/1/1990) SÚMULA CANCELADA: Cancelada.")
        # The previous wording of a changed súmula must never reach the corpus.
        self.assertEqual(page(entry.format("2 (SÚMULA ALTERADA)", changed) + first),
                         "<h4>Súmula 1 (cancelada)</h4>\n<p>Um.</p>\n<p>CORTE ESPECIAL, julgado em 1/1/1990.</p>\n<p>Cancelada.</p>\n"
                         "<h4>Súmula 2</h4>\n<p>Texto novo do estado-membro.</p>\n<p>TERCEIRA SEÇÃO, julgado em 10/9/2025, DJEN de 2/12/2025.</p>\n"
                         "<p>A Seção deliberou pela REVISÃO.</p>\n")
        revoked = entry.format("2 (SÚMULA REVOGADA)", "Dois. (SEGUNDA SEÇÃO, julgado em 1/1/1990) QUESTÃO DE ORDEM: Nota. "
                               "MODIFICAÇÃO DE TEXTO: REDAÇÃO ANTERIOR: Velho. SÚMULA REVOGADA: Revogada.")
        self.assertTrue(page(revoked + first).endswith("<h4>Súmula 2 (revogada)</h4>\n<p>Dois.</p>\n"
                                                       "<p>SEGUNDA SEÇÃO, julgado em 1/1/1990.</p>\n<p>Nota.</p>\n<p>Revogada.</p>\n"))
        for broken in (first + first, first + entry.format("3", "Três. (CORTE ESPECIAL, julgado em 1/1/1990)"), entry.format("2", changed), first + entry.format("2", "Sem julgamento."),
                       first + entry.format("2", "Dois. (CORTE ESPECIAL, julgado em 1/1/1990) AVISO: outro.")):
            with self.assertRaises(ValueError, msg=broken):
                page(broken)


if __name__ == "__main__":
    unittest.main()
