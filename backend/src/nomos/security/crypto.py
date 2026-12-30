"""AES-GCM for originals and extracted text; the key is external to the image."""

import base64
from functools import lru_cache
import os
from pathlib import Path
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


@lru_cache(maxsize=2)
def cipher(variable: str = "NOMOS_DATA_KEY") -> AESGCM:
    key = base64.b64decode(os.environ[variable], validate=True)
    if len(key) != 32:
        raise ValueError(f"{variable} must decode to exactly 32 bytes")
    return AESGCM(key)


def encrypt(data: bytes, context: bytes) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + cipher().encrypt(nonce, data, context)


def decrypt(data: bytes, context: bytes) -> bytes:
    return cipher().decrypt(data[:12], data[12:], context)


def blob_root() -> Path:
    root = Path(os.environ.get("NOMOS_BLOB_ROOT", "/app/private_blobs"))
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def blob_path(case_id: str, version_id: str) -> Path:
    # Both identifiers are validated UUIDs before they reach this function.
    return blob_root() / case_id / f"{version_id}.enc"


def write_blob(case_id: str, version_id: str, data: bytes) -> None:
    destination = blob_path(case_id, version_id)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    replace_file(destination, encrypt(data, version_id.encode()))


def replace_file(destination: Path, data: bytes) -> None:
    temporary = destination.with_suffix(".tmp")
    with temporary.open("xb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(destination)


def read_blob(case_id: str, version_id: str) -> bytes:
    return decrypt(blob_path(case_id, version_id).read_bytes(), version_id.encode())
