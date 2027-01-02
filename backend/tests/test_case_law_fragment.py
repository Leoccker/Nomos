"""Linking from the constitution page: fragment lines appended to the law note, client names in the case list."""
import base64
from contextlib import nullcontext
from datetime import date
import os
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

os.environ.setdefault("NOMOS_DATA_KEY", base64.b64encode(b"k" * 32).decode())

from fastapi import HTTPException

import nomos.api.cases as cases
import nomos.api.laws as laws
from nomos.security.context import RequestContext
from nomos.security.crypto import encrypt

TEXT = "Art. 5º Todos são iguais.\n\nI - homens e mulheres são iguais;\nII - ninguém será obrigado."


class AppendTests(unittest.TestCase):
    def test_lines_skip_blank_lines(self):
        self.assertEqual(laws._lines(TEXT)[1], "I - homens e mulheres são iguais;")

    def test_append_to_empty_note(self):
        self.assertEqual(laws._append("", "II - x"), "II - x")

    def test_append_keeps_existing_note(self):
        self.assertEqual(laws._append("minha nota", "II - x"), "minha nota\nII - x")

    def test_duplicate_line_is_not_appended(self):
        self.assertEqual(laws._append("nota\nII - x", "II - x"), "nota\nII - x")


class AddLawTests(unittest.TestCase):
    def _add(self, fragment, note="", inserted=1, saved=3):
        conn = Mock()
        conn.execute.side_effect = [
            Mock(one_or_none=Mock(return_value=Row(provision_id=7, content_sha256="h", text=TEXT,
                                                 valid_from=date(1998, 12, 16)))),
            Mock(rowcount=inserted),
        ]
        law = {"note": note, "source_version_id": saved}
        context = RequestContext(user_id=uuid4(), session_id=uuid4())
        with patch.object(laws, "transaction", return_value=nullcontext(conn)), \
                patch.object(laws, "require_case"), patch.object(laws, "audit") as audit, \
                patch.object(laws, "_laws", return_value=[law]), patch.object(laws, "_set_note") as set_note:
            result = laws.add_law(uuid4(), laws.AddLaw(source_version_id=3, fragment=fragment), context)
        return result, set_note, [call.args[3] for call in audit.call_args_list]

    def test_fragment_line_comes_from_server_text(self):
        result, set_note, ops = self._add(2)
        self.assertEqual(result["note"], "II - ninguém será obrigado.")
        self.assertTrue(result["created"])
        self.assertEqual(set_note.call_args.args[3], "II - ninguém será obrigado.")
        self.assertEqual(ops, ["law.add", "law.note"])

    def test_line_of_another_wording_says_which_one(self):
        result, _, _ = self._add(2, inserted=0, saved=9)
        self.assertEqual(result["note"], "[redação de 16/12/1998] II - ninguém será obrigado.")

    def test_without_fragment_note_is_untouched(self):
        result, set_note, ops = self._add(None, note="antiga", inserted=0)
        self.assertEqual(result["note"], "antiga")
        self.assertFalse(result["created"])
        set_note.assert_not_called()
        self.assertEqual(ops, ["law.add"])

    def test_out_of_range_fragment_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            self._add(9)
        self.assertEqual(raised.exception.status_code, 422)

    def test_note_over_limit_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            self._add(1, note="x" * 1990)
        self.assertEqual(raised.exception.status_code, 422)


class ClientNameTests(unittest.TestCase):
    def test_reads_client_name_from_profile(self):
        case_id = uuid4()
        sealed = encrypt(b'{"client_name": "Maria"}', cases._profile_context(case_id))
        self.assertEqual(cases._client_name(case_id, sealed), "Maria")

    def test_missing_or_unreadable_profile_gives_empty_name(self):
        self.assertEqual(cases._client_name(uuid4(), None), "")
        sealed = encrypt(b'{"client_name": "Maria"}', cases._profile_context(uuid4()))
        self.assertEqual(cases._client_name(uuid4(), sealed), "")


if __name__ == "__main__":
    unittest.main()
