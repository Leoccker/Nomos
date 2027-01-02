"""The súmulas are kept by hand in one file; a mistyped title must never become a wrong text or status."""

import json
import unittest

from nomos.ingestion.norms import DATA, article_label, norms
from nomos.ingestion.parser import parse_page, validate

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


if __name__ == "__main__":
    unittest.main()
