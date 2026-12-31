"""Destructive integration check for an isolated disposable Compose project.

Run from Projeto with Docker Engine running and a dedicated project name:
  python3 scripts/smoke_stage23.py --project nomos-stage23
"""

import argparse
from io import BytesIO
import json
from pathlib import Path
import secrets
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile


BASE = "http://127.0.0.1:8000"


def call(path, *, method="GET", token=None, payload=None, raw=None, headers=None):
    body = raw if raw is not None else json.dumps(payload).encode() if payload is not None else None
    request_headers = dict(headers or {})
    if token:
        request_headers["Authorization"] = "Bearer " + token
    if payload is not None:
        request_headers["Content-Type"] = "application/json"
    request = Request(BASE + path, data=body, headers=request_headers, method=method)
    try:
        with urlopen(request, timeout=25) as response:
            data = response.read()
            return response.status, json.loads(data) if data else None
    except HTTPError as error:
        data = error.read()
        try:
            detail = json.loads(data) if data else None
        except ValueError:
            detail = data.decode(errors="replace")[:300]
        return error.code, detail


def expect(status, result, wanted):
    assert status == wanted, (status, result, wanted)
    return result


def compose(project, *args, input_data=None):
    result = subprocess.run(["docker", "compose", "-p", project, *args],
                            cwd=Path(__file__).resolve().parents[1], input=input_data,
                            capture_output=True, check=False)
    if result.returncode:
        raise AssertionError((args, result.stderr.decode(errors="replace")[-1500:]))
    return result.stdout


def docx_bytes(text_value):
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("[Content_Types].xml", """<?xml version="1.0"?>
          <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Default Extension="xml" ContentType="application/xml"/>
          <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
          </Types>""")
        archive.writestr("_rels/.rels", """<?xml version="1.0"?>
          <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
          </Relationships>""")
        archive.writestr("word/document.xml", """<?xml version="1.0"?>
          <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body><w:p><w:r><w:t>""" + text_value + """</w:t></w:r></w:p></w:body></w:document>""")
    return output.getvalue()


def scanned_pdf(project, *, blank=False):
    script = """from io import BytesIO
from PIL import Image,ImageDraw,ImageFont
import sys
image=Image.new('RGB',(1800,350),'white')
if not %s:
 font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',43)
 ImageDraw.Draw(image).text((50,70),'Direito constitucional de defesa e contraditorio em processo judicial',fill='black',font=font)
output=BytesIO()
image.save(output,format='PDF',resolution=150)
sys.stdout.buffer.write(output.getvalue())
""" % ("True" if blank else "False")
    return compose(project, "exec", "-T", "worker", "python", "-c", script)


def wait_version(case_id, document_id, version_id, token):
    path = f"/api/v1/cases/{case_id}/documents/{document_id}"
    for _ in range(50):
        details = expect(*call(path, token=token), 200)
        row = next(item for item in details["versions"] if item["id"] == version_id)
        if row["processing_status"] in ("ready", "partial", "failed"):
            return row
        time.sleep(0.3)
    raise AssertionError("worker timed out")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    marker = secrets.token_hex(5)
    password = "Stage23-" + secrets.token_urlsafe(18)
    emails = [f"stage23-{marker}-{name}@example.org" for name in ("alice", "bob")]
    for email in emails:
        compose(args.project, "run", "-T", "--rm", "admin", "create-user", "--email", email,
                "--password-stdin", input_data=(password + "\n").encode())
    tokens = []
    for email in emails:
        login = expect(*call("/api/v1/auth/login", method="POST", payload={"email": email,
                                 "password": password}), 200)
        tokens.append(login["access_token"])
    alice, bob = tokens
    alice_id = expect(*call("/api/v1/auth/me", token=alice), 200)["id"]
    expect(*call("/api/v1/cases"), 401)
    a = expect(*call("/api/v1/cases", method="POST", token=alice,
                     payload={"title": "Caso A"}), 201)["id"]
    b = expect(*call("/api/v1/cases", method="POST", token=alice,
                     payload={"title": "Caso B"}), 201)["id"]
    expect(*call(f"/api/v1/cases/{a}", token=bob), 404)
    expect(*call(f"/api/v1/cases/{a}/laws", token=bob), 404)
    assert {item["id"] for item in expect(*call("/api/v1/cases", token=alice), 200)} >= {a, b}
    assert expect(*call("/api/v1/cases", token=bob), 200) == []
    for _ in range(4):  # exercise the shared SQLAlchemy pool across scoped transactions
        expect(*call(f"/api/v1/cases/{a}", token=alice), 200)
        expect(*call(f"/api/v1/cases/{a}", token=bob), 404)
        expect(*call(f"/api/v1/cases/{b}", token=alice), 200)
    pool_probe = """from uuid import UUID
from sqlalchemy import text
from nomos.db import get_engine
from nomos.security.context import RequestContext,transaction
import sys
user=UUID(sys.argv[1]); first=UUID(sys.argv[2]); second=UUID(sys.argv[3]); context=RequestContext(user,UUID(int=0))
with get_engine().connect() as conn:
 assert conn.execute(text('SELECT count(*) FROM legal_case')).scalar_one()==0
for case in (first,second,first):
 with transaction(context=context,case_id=case) as conn:
  assert conn.execute(text('SELECT count(*) FROM legal_case')).scalar_one()==1
 with get_engine().connect() as conn:
  assert conn.execute(text('SELECT count(*) FROM legal_case')).scalar_one()==0
"""
    compose(args.project, "exec", "-T", "api", "python", "-c", pool_probe, alice_id, a, b)
    upload_a = expect(*call(f"/api/v1/cases/{a}/documents", method="POST", token=alice,
                            raw=b"Direito constitucional de defesa e contraditorio em processo judicial.",
                            headers={"Content-Type": "text/plain", "X-Filename": "teste.txt"}), 202)
    doc, version = upload_a["document_id"], upload_a["version_id"]
    expect(*call(f"/api/v1/cases/{a}/documents/{doc}", token=bob), 404)
    expect(*call(f"/api/v1/cases/{b}/documents/{doc}", token=alice), 404)
    assert wait_version(a, doc, version, alice)["processing_status"] == "ready"
    assert "defesa" in expect(*call(f"/api/v1/cases/{a}/documents/{doc}/versions/{version}/text",
                                  token=alice), 200)["text"]
    assert expect(*call(f"/api/v1/cases/{a}/documents/search?q=defesa", token=alice), 200)
    assert expect(*call(f"/api/v1/cases/{b}/documents/search?q=defesa", token=alice), 200) == []
    assert expect(*call(f"/api/v1/cases/{a}/documents/search?q=defesa", token=bob), 404)
    # Repeated document.list events, as old cases have, must not push the earlier search out of the audit.
    list_events = """from sqlalchemy import create_engine,text
import os,sys
with create_engine(os.environ['DATABASE_URL']).begin() as conn:
 conn.execute(text("INSERT INTO audit_event(id,case_id,actor_id,operation,outcome,created_at) "
                   "SELECT gen_random_uuid(),:case,:actor,'document.list','ok',now()+n*interval '1 millisecond' "
                   "FROM generate_series(1,250) n"), {'case':sys.argv[1],'actor':sys.argv[2]})
"""
    compose(args.project, "run", "-T", "--rm", "--entrypoint", "python", "admin",
            "-c", list_events, b, alice_id)
    operations = [entry["operation"] for entry in expect(*call(f"/api/v1/cases/{b}/auditoria", token=alice), 200)]
    assert "document.search" in operations and operations.count("document.list") == 1, operations
    expect(*call(f"/api/v1/cases/{a}/documents", method="POST", token=alice,
                 raw=b"x" * (20 * 1024 * 1024 + 1),
                 headers={"Content-Type": "text/plain", "X-Filename": "grande.txt"}), 413)
    expect(*call(f"/api/v1/cases/{a}/documents", method="POST", token=alice,
                 raw=b"%PDF-erro", headers={"Content-Type": "text/plain", "X-Filename": "erro.pdf"}), 415)
    second = expect(*call(f"/api/v1/cases/{a}/documents/{doc}/versions", method="POST", token=alice,
                          raw=docx_bytes("Direito de ampla defesa e respeito ao devido processo legal."),
                          headers={"Content-Type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                   "X-Filename": "nova.docx"}), 202)
    assert wait_version(a, doc, second["version_id"], alice)["processing_status"] == "ready"
    pdf = expect(*call(f"/api/v1/cases/{a}/documents", method="POST", token=alice,
                       raw=scanned_pdf(args.project),
                       headers={"Content-Type": "application/pdf", "X-Filename": "escaneado.pdf"}), 202)
    pdf_row = wait_version(a, pdf["document_id"], pdf["version_id"], alice)
    assert pdf_row["processing_status"] == "ready", pdf_row
    assert pdf_row["extraction_method"] == "ocr", pdf_row
    ocr_text = expect(*call(f"/api/v1/cases/{a}/documents/{pdf['document_id']}/versions/"
                            f"{pdf['version_id']}/text", token=alice), 200)
    assert "defesa" in ocr_text["text"].lower()
    assert ocr_text["pages"][0]["method"] == "ocr" and ocr_text["pages"][0]["quality_score"] > 35
    blank = expect(*call(f"/api/v1/cases/{a}/documents", method="POST", token=alice,
                         raw=scanned_pdf(args.project, blank=True),
                         headers={"Content-Type": "application/pdf", "X-Filename": "vazio.pdf"}), 202)
    blank_row = wait_version(a, blank["document_id"], blank["version_id"], alice)
    assert blank_row["processing_status"] == "failed" and blank_row["failure_code"] == "no_useful_text"
    assert expect(*call(f"/api/v1/cases/{a}/documents/{blank['document_id']}", token=alice), 200)["current_version_id"] is None
    expect(*call(f"/api/v1/cases/{a}/documents/{blank['document_id']}/versions/{blank['version_id']}/retry",
                 method="POST", token=alice), 202)
    assert wait_version(a, blank["document_id"], blank["version_id"], alice)["processing_status"] == "failed"
    expect(*call(f"/api/v1/cases/{a}/documents/{doc}/versions/{version}/restore",
                 method="POST", token=alice), 200)
    assert expect(*call(f"/api/v1/cases/{a}/documents/{doc}", token=alice), 200)["current_version_id"] == version
    assert "contraditorio" in expect(*call(f"/api/v1/cases/{a}/documents/{doc}/versions/{version}/text",
                                         token=alice), 200)["text"]
    # Another account cannot alter the case either; it does not even learn the case exists.
    expect(*call(f"/api/v1/cases/{a}/laws", method="POST", token=bob,
                 payload={"source_version_id": 1}), 404)
    expect(*call(f"/api/v1/cases/{a}/laws/1", method="DELETE", token=bob), 404)
    expect(*call(f"/api/v1/cases/{a}/laws/1", method="PATCH", token=bob, payload={"note": "x"}), 404)
    expect(*call(f"/api/v1/cases/{a}", method="PATCH", token=bob,
                 payload={"title": "Denied"}), 404)
    expect(*call(f"/api/v1/cases/{a}/documents", method="POST", token=bob,
                 raw=b"sem permissao", headers={"Content-Type": "text/plain", "X-Filename": "x.txt"}), 404)
    for _ in range(3):  # the screen polls the list while a document is processing
        expect(*call(f"/api/v1/cases/{a}/documents", token=alice), 200)
        expect(*call(f"/api/v1/cases/{a}", token=alice), 200)  # another event between two lists
    audit = expect(*call(f"/api/v1/cases/{a}/auditoria", token=alice), 200)
    assert [entry["operation"] for entry in audit].count("document.list") == 1
    assert audit and all("text" not in str(entry) for entry in audit)
    assert any(entry["outcome"] == "denied" and entry["operation"] == "case.access" for entry in audit)
    # Only reading the audit itself logs audit.read.
    assert "audit.read" not in [entry["operation"] for entry in audit]
    assert "audit.read" in [entry["operation"] for entry in
                            expect(*call(f"/api/v1/cases/{a}/auditoria", token=alice), 200)]
    # One document goes with both versions, search text and files; the other documents of the case stay.
    stored = f"""SELECT (SELECT count(*) FROM private_chunk WHERE version_id IN ('{version}','{second['version_id']}')),
        (SELECT count(*) FROM document_version WHERE document_id='{doc}'),(SELECT count(*) FROM document WHERE case_id='{a}')"""
    def database(statement):
        return compose(args.project, "exec", "-T", "db", "psql", "-U", "nomos_admin", "-d", "nomos",
                       "-Atqc", statement).decode().strip()
    def files():
        return set(compose(args.project, "exec", "-T", "api", "ls", f"/app/private_blobs/{a}").decode().split())
    assert database(stored) == "2|2|3" and len(files()) == 4, (database(stored), files())
    expect(*call(f"/api/v1/cases/{a}/documents/{doc}", method="DELETE", token=bob), 404)
    expect(*call(f"/api/v1/cases/{b}/documents/{doc}", method="DELETE", token=alice), 404)
    assert database(stored) == "2|2|3"
    expect(*call(f"/api/v1/cases/{a}/documents/{doc}", method="DELETE", token=alice), 204)
    assert database(stored) == "0|0|2", database(stored)
    assert files() == {f"{pdf['version_id']}.enc", f"{blank['version_id']}.enc"}, files()
    for method, path in (("GET", ""), ("DELETE", ""), ("GET", f"/versions/{version}/text")):
        expect(*call(f"/api/v1/cases/{a}/documents/{doc}{path}", method=method, token=alice), 404)
    found = expect(*call(f"/api/v1/cases/{a}/documents/search?q=defesa", token=alice), 200)
    assert {item["version_id"] for item in found} == {pdf["version_id"]}, found
    assert "document.delete" in [entry["operation"] for entry in
                                 expect(*call(f"/api/v1/cases/{a}/auditoria", token=alice), 200)]
    expect(*call(f"/api/v1/cases/{a}", method="DELETE", token=alice), 204)
    expect(*call(f"/api/v1/cases/{a}", token=alice), 404)
    expect(*call(f"/api/v1/cases/{a}", method="DELETE", token=alice), 204)
    assert expect(*call("/api/v1/cases", token=alice), 200)[0]["id"] == b
    # Simulate a restored database row, then prove the external tombstone removes it.
    restore_probe = """from sqlalchemy import create_engine,text
from uuid import UUID
import os,sys
with create_engine(os.environ['DATABASE_URL']).begin() as conn:
 conn.execute(text("INSERT INTO legal_case(id,owner_id,title) VALUES(:id,:owner,'restored')"),
              {'id':UUID(sys.argv[1]),'owner':UUID(sys.argv[2])})
"""
    compose(args.project, "run", "-T", "--rm", "--entrypoint", "python", "admin",
            "-c", restore_probe, a, alice_id)
    blob_probe = """from pathlib import Path
import sys
directory=Path('/app/private_blobs')/sys.argv[1]
directory.mkdir(parents=True,exist_ok=True)
(directory/'restored.enc').write_bytes(b'restored blob')
"""
    compose(args.project, "exec", "-T", "api", "python", "-c", blob_probe, a)
    compose(args.project, "run", "-T", "--rm", "reconcile")
    verify_replay = """from sqlalchemy import create_engine,text
from uuid import UUID
import os,sys
with create_engine(os.environ['DATABASE_URL']).connect() as conn:
 assert conn.execute(text('SELECT count(*) FROM legal_case WHERE id=:id'),
                     {'id':UUID(sys.argv[1])}).scalar_one()==0
"""
    compose(args.project, "run", "-T", "--rm", "--entrypoint", "python", "admin",
            "-c", verify_replay, a)
    no_blob_probe = """from pathlib import Path
import sys
assert not (Path('/app/private_blobs')/sys.argv[1]).exists()
"""
    compose(args.project, "exec", "-T", "api", "python", "-c", no_blob_probe, a)
    reset_token = compose(args.project, "run", "-T", "--rm", "admin", "issue-reset",
                          "--email", emails[1]).decode().strip()
    new_password = "Reset-" + secrets.token_urlsafe(18)
    expect(*call("/api/v1/auth/reset-password", method="POST",
                 payload={"token": reset_token, "new_password": new_password}), 200)
    expect(*call("/api/v1/auth/me", token=bob), 401)
    expect(*call("/api/v1/auth/login", method="POST",
                 payload={"email": emails[1], "password": new_password}), 200)
    # A case stuck in a failed deletion is hidden from its owner, but must go with the account too.
    stuck = expect(*call("/api/v1/cases", method="POST", token=alice, payload={"title": "Preso"}), 201)["id"]
    database(f"UPDATE legal_case SET status='deletion_failed' WHERE id='{stuck}'")
    expect(*call("/api/v1/auth/delete-account", method="POST", payload={"password": password}), 401)
    expect(*call("/api/v1/auth/delete-account", method="POST", token=alice, payload={"password": "errada"}), 403)
    expect(*call(f"/api/v1/cases/{b}", token=alice), 200)
    expect(*call("/api/v1/auth/delete-account", method="POST", token=alice, payload={"password": password}), 204)
    expect(*call("/api/v1/auth/me", token=alice), 401)
    expect(*call("/api/v1/auth/login", method="POST", payload={"email": emails[0], "password": password}), 401)
    left = f"""SELECT (SELECT count(*) FROM app_user WHERE email='{emails[0]}'),
        (SELECT count(*) FROM legal_case WHERE owner_id='{alice_id}'),
        (SELECT count(*) FROM auth_session WHERE user_id='{alice_id}'),
        (SELECT email||password_hash||active FROM app_user WHERE id='{alice_id}')"""
    assert database(left) == f"0|0|0|deleted:{alice_id}false", database(left)
    compose(args.project, "run", "-T", "--rm", "reconcile")  # replaying it again must not fail
    # The address is free for a new account, and the other account is untouched.
    compose(args.project, "run", "-T", "--rm", "admin", "create-user", "--email", emails[0],
            "--password-stdin", input_data=(password + "\n").encode())
    expect(*call("/api/v1/auth/login", method="POST", payload={"email": emails[1], "password": new_password}), 200)
    print("stage 2/3 API smoke passed: auth, two users, two cases, RLS, TXT/DOCX/PDF OCR, retry, version, search, audit, deletion")


if __name__ == "__main__":
    main()
