"""The evaluation holdout cannot be frozen from a draft or read as plaintext."""

from collections import Counter
import json
from pathlib import Path
import secrets
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from freeze_eval import freeze, read_reviewed  # noqa: E402
from nomos.ingestion.constitution import parse_constitution  # noqa: E402


class FreezeGateTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "backend/data/manifests/constitution.json").read_text())
        raw = (ROOT / "backend/data/raw" / self.manifest["source_file"]).read_bytes()
        self.parsed = parse_constitution(raw)
        self.queue = json.loads((ROOT / "backend/data/eval/review_queue.json").read_text())

    def test_draft_cannot_be_frozen(self):
        path = ROOT / "backend/data/eval/review_queue.json"
        with self.assertRaisesRegex(ValueError, "human approval"):
            read_reviewed(path, self.manifest["source_sha256"], self.parsed,
                          {"development", "calibration"})

    def test_approved_final_is_sealed_and_manifested(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            reviewed = json.loads(json.dumps(self.queue))
            for row in reviewed["examples"]:
                row.update(review_status="approved", reviewed_by="synthetic-test",
                           reviewed_at="2026-09-25")
            dev_path = temp / "reviewed.json"
            dev_path.write_text(json.dumps(reviewed))
            final_rows = []
            used = {ref["article_ref"] for row in self.queue["examples"]
                    for ref in [row] + row.get("alternative_refs", []) if ref.get("norm") == "cf"}
            free = [item for item in self.parsed["cf"]
                    if item.ref not in used and item.source_status == "texto_consolidado"][:10]
            for number, article in enumerate(free, 1):
                ref = article.ref
                final_rows.append({"id": f"SYN-{number}", "split": "final_test",
                                   "question": f"Pergunta sintética sobre o artigo {ref} da Constituição?",
                                   "supported": True, "norm": "cf", "article_ref": ref,
                                   "evidence_anchor": article.text[:40], "area": "test-only",
                                   "review_status": "approved", "reviewed_by": "synthetic-test",
                                   "reviewed_at": "2026-09-25"})
            final_path = temp / "final.json"
            final_path.write_text(json.dumps({"source_sha256": self.manifest["source_sha256"],
                                              "examples": final_rows}))
            output = temp / "locked"
            result = freeze(dev_path, final_path, output, secrets.token_bytes(32))
            expected = Counter(row["split"] for row in self.queue["examples"])
            self.assertEqual(result["counts"], {**expected, "final_test": 10})
            self.assertNotIn(b"Pergunta", (output / "final_test.enc").read_bytes())
            with self.assertRaisesRegex(ValueError, "immutable"):
                freeze(dev_path, final_path, output, secrets.token_bytes(32))


if __name__ == "__main__":
    unittest.main()
