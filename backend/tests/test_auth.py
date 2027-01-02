from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

os.environ.setdefault("AUTH_DATABASE_URL", "postgresql+psycopg://unused@localhost/unused")

from fastapi import HTTPException

from nomos.security import auth, delete, reconcile
from nomos.security.context import RequestContext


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

    def test_only_a_remembered_session_lasts_thirty_days(self):
        for options, seconds in (({}, 12 * 3600), ({"remember": False}, 12 * 3600), ({"remember": True}, 30 * 86400)):
            engine = _engine(self.user)
            with patch.object(auth, "auth_engine", return_value=engine):
                response = auth.login(auth.LoginRequest(email="alvo@example.org", password="senha-correta-123", **options))
            stored = engine.begin.return_value.__enter__.return_value.execute.call_args.args[1]["expires"]
            self.assertEqual(response["expires_in"], seconds)
            self.assertAlmostEqual((stored - auth.datetime.now(auth.timezone.utc)).total_seconds(), seconds, delta=60)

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

    def test_wrong_passwords_on_account_deletion_share_the_login_limit(self):
        context = RequestContext(uuid4(), uuid4())

        def remove(password):
            with patch.object(auth, "auth_engine", return_value=_engine(self.user)), \
                 patch.object(auth, "me", return_value={"email": "alvo@example.org"}), \
                 patch.object(auth, "delete_account") as deleted:
                try:
                    auth.remove_account(auth.DeleteAccountRequest(password=password), context)
                    return 204, deleted.called
                except HTTPException as error:
                    return error.status_code, deleted.called
        self.assertEqual([remove("senha-errada-123") for _ in range(3)], [(403, False)] * 3)
        for _ in range(2):
            with self.assertRaises(HTTPException):
                self._login("alvo@example.org", "senha-errada-123", self.user)
        self.assertEqual(remove("senha-correta-123"), (429, False))
        auth.login_failures.clear()
        self.assertEqual(remove("senha-correta-123"), (204, True))


class CloseAccountTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ledger = Path(directory.name) / "deletions.log"
        environment = patch.dict(os.environ, {"NOMOS_LEDGER_PATH": str(self.ledger), "DATABASE_URL": "unused",
                                              "NOMOS_BLOB_ROOT": directory.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.conn = MagicMock()
        self.conn.execute.return_value.scalar_one.return_value = False  # close_account(): a case is still there

    def test_case_created_meanwhile_keeps_the_account_and_writes_no_tombstone(self):
        self.conn.execute.return_value.scalars.return_value.all.return_value = []
        with patch.object(delete, "transaction") as transaction, self.assertRaises(HTTPException) as refused:
            transaction.return_value.__enter__.return_value = self.conn
            transaction.return_value.__exit__.return_value = False
            delete.delete_account(RequestContext(uuid4(), uuid4()))
        self.assertEqual((refused.exception.status_code, self.ledger.exists()), (409, False))

    def test_reconcile_reports_a_leftover_case_without_stopping(self):
        user_id = uuid4()
        self.ledger.write_text(f"{user_id} account\n")
        output = StringIO()
        with patch.object(reconcile, "create_engine") as engine, redirect_stdout(output):
            engine.return_value.begin.return_value.__enter__.return_value = self.conn
            reconcile.main()
        self.assertIn(f"WARNING: closed account {user_id} still owns a case", output.getvalue())
        self.assertIn("Replayed 1 deletion tombstones", output.getvalue())


if __name__ == "__main__":
    unittest.main()
