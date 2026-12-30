import base64
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag

from nomos.security import crypto
from nomos.security.rotate import reencrypt, rotate_files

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


if __name__ == "__main__":
    unittest.main()
