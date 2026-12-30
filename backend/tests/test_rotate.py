import base64
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from cryptography.exceptions import InvalidTag

from nomos.security import crypto
from nomos.security.rotate import COLUMNS, main, reencrypt, rotate_files, rotate_rows

KEYS = {name: base64.b64encode(name.encode() * 32).decode() for name in "abc"}


class RotateTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(crypto.cipher.cache_clear)
        environment = patch.dict(os.environ, {"NOMOS_BLOB_ROOT": directory.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.use("a")

    def use(self, current, previous=None):
        os.environ["NOMOS_DATA_KEY"] = KEYS[current]
        os.environ["NOMOS_DATA_KEY_PREVIOUS"] = KEYS[previous] if previous else ""
        crypto.cipher.cache_clear()

    def test_value_moves_to_the_new_key_once(self):
        old = crypto.encrypt(b"nota", b"ctx")
        self.use("b", previous="a")
        new = reencrypt(old, b"ctx")
        self.assertEqual(crypto.decrypt(new, b"ctx"), b"nota")
        self.assertIsNone(reencrypt(new, b"ctx"))

    def test_unknown_key_stops_the_rotation(self):
        old = crypto.encrypt(b"nota", b"ctx")
        self.use("b", previous="c")
        with self.assertRaises(InvalidTag):
            reencrypt(old, b"ctx")

    def test_files_survive_an_interrupted_run(self):
        crypto.write_blob("caso", "v1", b"original")
        crypto.blob_path("caso", "v1").with_suffix(".tmp").write_bytes(b"parcial")
        self.use("b", previous="a")
        self.assertEqual(rotate_files(), 1)
        self.assertEqual(rotate_files(), 0)
        self.assertEqual(crypto.read_blob("caso", "v1"), b"original")
        self.assertEqual([path.name for path in Path(os.environ["NOMOS_BLOB_ROOT"]).glob("*/*")], ["v1.enc"])

    def test_missing_or_repeated_key_is_refused(self):
        for previous in (None, "a"):
            self.use("a", previous=previous)
            with self.assertRaisesRegex(SystemExit, "NOMOS_DATA_KEY_PREVIOUS"):
                main()

    def test_unlisted_encrypted_column_stops_before_any_change(self):
        conn = Mock()
        conn.execute.return_value = [*COLUMNS, ("new_table", "secret_ciphertext")]
        with self.assertRaisesRegex(SystemExit, "secret_ciphertext"):
            rotate_rows(conn)
        conn.execute.assert_called_once()

    def test_rows_move_to_the_new_key(self):
        old = crypto.encrypt(b"nota", b"m1")
        self.use("b", previous="a")
        updates = []

        def execute(statement, params=None, **_):
            sql = str(statement)
            if "information_schema" in sql:
                return list(COLUMNS)
            if sql.startswith("UPDATE"):
                updates.append((sql, params))
            return [("m1", old)] if sql.startswith("SELECT id,question_ciphertext") else []

        self.assertEqual(rotate_rows(Mock(execute=execute)), 1)
        [(sql, params)] = updates
        self.assertIn("UPDATE chat_message SET question_ciphertext", sql)
        self.assertEqual((params["id"], crypto.decrypt(params["data"], b"m1")), ("m1", b"nota"))


if __name__ == "__main__":
    unittest.main()
