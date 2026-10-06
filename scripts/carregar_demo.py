"""Loads a fictitious demo case folder into the local MVP through the public API.

Usage (from Projeto, with the MVP running):
  python3 scripts/carregar_demo.py demo/caso-tributos-autarquia --title "..." \
      --access-file demo/caso-acesso-informacao-escola/acesso-local.txt

The access file holds the local demo account ("E-mail:" and "Senha:" lines) and is ignored by Git.
Without it, the password is asked in the terminal.
"""
import argparse
from getpass import getpass
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"
MEDIA = {".pdf": "application/pdf", ".txt": "text/plain",
         ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def call(path, *, method="GET", token=None, payload=None, raw=None, headers=None):
    headers = dict(headers or {})
    if token:
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        raw, headers["Content-Type"] = json.dumps(payload).encode(), "application/json"
    try:
        with urlopen(Request(BASE + path, data=raw, headers=headers, method=method), timeout=60) as response:
            return json.loads(response.read() or b"null")
    except HTTPError as error:
        raise SystemExit(f"{method} {path} falhou: HTTP {error.code} {error.read()[:300]!r}") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--email", default="demo.nomos@example.org")
    parser.add_argument("--access-file", type=Path)
    parser.add_argument("--confidential", action="store_true")
    args = parser.parse_args()
    fields = {}
    if args.access_file:
        for line in args.access_file.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition(":")
            fields[key.strip().casefold()] = value.strip()
    email = fields.get("e-mail", args.email)
    password = fields.get("senha") or getpass(f"Senha de {email}: ")
    token = call("/api/v1/auth/login", method="POST", payload={"email": email, "password": password})["access_token"]
    case = call("/api/v1/cases", method="POST", token=token,
                payload={"title": args.title, "is_confidential": args.confidential})
    documents = []
    for file in sorted(path for path in args.folder.iterdir() if path.suffix in MEDIA and path.name[:2].isdigit()):
        sent = call(f"/api/v1/cases/{case['id']}/documents", method="POST", token=token, raw=file.read_bytes(),
                    headers={"Content-Type": MEDIA[file.suffix], "X-Filename": file.name})
        for _ in range(120):
            detail = call(f"/api/v1/cases/{case['id']}/documents/{sent['document_id']}", token=token)
            version = next(item for item in detail["versions"] if item["id"] == sent["version_id"])
            if version["processing_status"] in ("ready", "partial", "failed"):
                break
            time.sleep(1)
        documents.append({"filename": file.name, "document_id": sent["document_id"], "version_id": sent["version_id"],
                          "version_no": version["version_no"], "processing_status": version["processing_status"]})
        print(f"{file.name}: {version['processing_status']}")
    manifest = {"case_id": case["id"], "title": args.title, "is_confidential": args.confidential,
                "demo_email": email, "documents": documents}
    (args.folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Caso", case["id"])


if __name__ == "__main__":
    main()
