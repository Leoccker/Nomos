"""The update command must refuse a bad page without touching the pinned snapshot."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from nomos.ingestion.norms import DATA
from nomos.ingestion import planalto
from nomos.ingestion.planalto import trim, update

SCRIPT = b'<script id="f5_cspm">'


class UpdateTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name) / "data"
        shutil.copytree(DATA, self.data, ignore=shutil.ignore_patterns("cdc-*"))
        self.path = self.data / "manifests/constitution.json"
        self.page = (self.data / "raw" / self.manifest()["source_file"]).read_bytes()

    def manifest(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def files(self):
        return {path: path.read_bytes() for path in self.data.rglob("*") if path.is_file()}

    def edit(self, old, new):
        old, new = old.encode("cp1252"), new.encode("cp1252")
        self.assertIn(old, self.page)
        return self.page.replace(old, new)

    def assert_refused(self, page, message):
        before = self.files()
        with self.assertRaisesRegex(ValueError, message):
            update(self.path, page, None)
        self.assertEqual(self.files(), before)

    def test_only_the_antibot_token_changed(self):
        before = self.files()
        self.assertIsNone(update(self.path, trim(self.page) + SCRIPT + b"outro token</script>", '"novo"'))
        self.assertEqual(self.files(), before)

    def test_spaces_added_after_a_utf16_page_are_cut(self):
        page = "<p>Lei Maria da Penha</p>".encode("utf-16")
        self.assertEqual(trim(page + b" " * 1559), page)
        dash = "Lei \u2013".encode("utf-16-le")  # its last byte is 0x20 too, but belongs to the character
        self.assertEqual(trim("Lei \u2020".encode("utf-16-be")), "Lei \u2020".encode("utf-16-be"))
        self.assertEqual(trim(dash), dash)

    def test_changed_text_is_pinned_and_reported(self):
        old = self.manifest()
        page = self.edit("mini, pequenos e", "micro, pequenos e")
        result = update(self.path, page + SCRIPT + b"x</script>", '"novo"')
        self.assertIn("micro, pequenos e", result)
        self.assertNotIn("Sumiram", result)
        new = self.manifest()
        self.assertEqual(new["etag"], '"novo"')
        self.assertNotEqual(new["source_sha256"], old["source_sha256"])
        self.assertEqual(new["norms"], old["norms"])
        self.assertFalse((self.data / "raw" / old["source_file"]).exists())
        queue = json.loads((self.data / "eval/review_queue.json").read_text(encoding="utf-8"))
        self.assertEqual(queue["source_sha256"], new["source_sha256"])
        self.assertIsNone(update(self.path, page, '"novo"'))

    def test_broken_evaluation_anchor_keeps_the_queue_on_the_old_source(self):
        old = self.manifest()["source_sha256"]
        result = update(self.path, self.edit("rias anuais remuneradas", "rias anuais pagas"), None)
        self.assertIn("avaliação MVP-014: cf art. 7", result)
        queue = json.loads((self.data / "eval/review_queue.json").read_text(encoding="utf-8"))
        self.assertEqual(queue["source_sha256"], old)

    def test_vanished_paragraph_needs_explicit_acceptance(self):
        page = self.page.replace("§ 19. A devolução de que trata".encode("cp1252"), "A devolução de que trata".encode("cp1252"))
        self.assertNotEqual(page, self.page)
        self.assert_refused(page, "cf art. 195, §19")
        self.assertIn("- cf art. 195, §19", update(self.path, page, None, accept_missing=True))

    def test_struck_paragraph_is_not_a_vanished_one(self):
        # How Planalto shows a revoked paragraph or a provisional measure that lapsed.
        page = self.edit("§ 19. A devolução de que trata o § 18",
                         "<strike>§ 19. A devolução de que trata o § 18 não será computada na receita corrente líquida da União</strike> ")
        self.assertIn("-§ 19.", update(self.path, page, None))

    def test_new_law_needs_only_the_curated_manifest(self):
        manifest = self.manifest()
        for field in ("source_file", "source_sha256", "retrieved_on"):
            del manifest[field]
        for spec in manifest["norms"].values():
            for field in ("base_article_range", "suffixed_articles", "revoked_articles", "expected_article_count"):
                del spec[field]
        path = self.data / "manifests/nova.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertIn("0 → 283 artigos", update(path, self.page, None))
        self.assertTrue(json.loads(path.read_text(encoding="utf-8"))["source_file"].startswith("nova-"))
        self.assertIsNone(update(path, self.page, None))

    def test_challenge_page_is_refused(self):
        self.assert_refused(b"<html><body>Request Rejected</body></html>", "ADCT")

    def test_truncated_page_is_refused(self):
        self.assert_refused(self.page[:-200_000], "Sumiram")

    def test_unreadable_article_line_is_refused(self):
        self.assert_refused(self.edit("Art. 196.", "Arts. 196."), "parecem artigo")

    def test_sumulas_kept_by_hand_are_never_fetched(self):
        with (patch.object(planalto, "refresh", return_value=None) as refresh, patch("sys.argv", ["planalto"]),
              self.assertRaises(SystemExit) as stopped):
            planalto.main()
        self.assertEqual(stopped.exception.code, 0)
        self.assertEqual([call.args[0] for call in refresh.call_args_list],
                         [path for path in planalto.manifest_paths() if path.stem not in ("sv", "stj")])


if __name__ == "__main__":
    unittest.main()
