import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("AUTH_DATABASE_URL", "postgresql+psycopg://unused@localhost/unused")

from fastapi import HTTPException

from nomos.security import auth


def _engine(row):
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value.execute.return_value.one_or_none.return_value = row
    return engine


class LoginHardeningTests(unittest.TestCase):
    def setUp(self):
        auth.login_failures.clear()
        self.user = MagicMock(id="u1", password_hash=auth.password_hasher.hash("senha-correta-123"))

    def _login(self, email, password, row):
        with patch.object(auth, "auth_engine", return_value=_engine(row)):
            return auth.login(auth.LoginRequest(email=email, password=password))

    def test_unknown_email_still_pays_argon2(self):
        with patch.object(auth, "password_hasher", MagicMock(wraps=auth.password_hasher)) as hasher:
            with self.assertRaises(HTTPException) as raised:
                self._login("ninguem@example.org", "qualquer-senha-123", None)
        self.assertEqual(raised.exception.status_code, 401)
        hasher.verify.assert_called_once()

    def test_sixth_attempt_is_refused_even_with_right_password(self):
        for _ in range(auth.LOGIN_MAX_FAILURES):
            with self.assertRaises(HTTPException):
                self._login("alvo@example.org", "senha-errada-123", self.user)
        with self.assertRaises(HTTPException) as raised:
            self._login("alvo@example.org", "senha-correta-123", self.user)
        self.assertEqual(raised.exception.status_code, 429)

    def test_success_clears_the_counter(self):
        with self.assertRaises(HTTPException):
            self._login("alvo@example.org", "senha-errada-123", self.user)
        self._login("alvo@example.org", "senha-correta-123", self.user)
        self.assertNotIn("alvo@example.org", auth.login_failures)

    def test_stale_emails_are_pruned_when_the_table_grows(self):
        stale = auth.time.monotonic() - auth.LOGIN_WINDOW_SECONDS - 1
        auth.login_failures.update({f"x{n}@example.org": [stale] for n in range(auth.LOGIN_TRACKED_EMAILS + 1)})
        with self.assertRaises(HTTPException):
            self._login("novo@example.org", "senha-errada-123", None)
        self.assertEqual(list(auth.login_failures), ["novo@example.org"])


if __name__ == "__main__":
    unittest.main()
