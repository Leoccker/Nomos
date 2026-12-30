"""Re-encrypt everything from NOMOS_DATA_KEY_PREVIOUS to NOMOS_DATA_KEY. Safe to run again after a failure."""

import os

from cryptography.exceptions import InvalidTag
from sqlalchemy import create_engine, text

from nomos.api.cases import _profile_context
from nomos.api.laws import _note_context
from nomos.security.crypto import blob_root, cipher, decrypt, encrypt, replace_file


def _row_context(row_id) -> bytes:
    return str(row_id).encode()


# (table, encrypted column): (key columns, function that builds the associated data from them)
COLUMNS = {
    ("legal_case", "profile_ciphertext"): (("id",), _profile_context),
    ("case_law", "note_ciphertext"): (("case_id", "provision_id"), _note_context),
    ("document_version", "extracted_ciphertext"): (("id",), _row_context),
    ("chat_message", "question_ciphertext"): (("id",), _row_context),
    ("chat_message", "response_ciphertext"): (("id",), _row_context),
    ("chat_citation", "citation_ciphertext"): (("id",), _row_context),
}


def reencrypt(data: bytes, context: bytes) -> bytes | None:
    """None when the value already uses the current key; InvalidTag when neither key opens it."""
    try:
        decrypt(data, context)
        return None
    except InvalidTag:
        return encrypt(cipher("NOMOS_DATA_KEY_PREVIOUS").decrypt(data[:12], data[12:], context), context)


def rotate_files() -> int:
    changed = 0
    for path in blob_root().glob("*/*.enc"):
        path.with_suffix(".tmp").unlink(missing_ok=True)  # left by an interrupted run
        if (data := reencrypt(path.read_bytes(), path.stem.encode())) is not None:
            replace_file(path, data)
            changed += 1
    return changed


def rotate_rows(conn) -> int:
    stored = {tuple(row) for row in conn.execute(text("""SELECT table_name,column_name
        FROM information_schema.columns WHERE table_schema='public' AND data_type='bytea'"""))}
    if stored != set(COLUMNS):
        raise SystemExit(f"Encrypted columns differ from the rotation list: {sorted(stored ^ set(COLUMNS))}")
    # Published document versions are immutable by trigger; only this transaction skips it.
    conn.execute(text("SET LOCAL session_replication_role = replica"))
    changed = 0
    for (table, column), (keys, context) in COLUMNS.items():
        where = " AND ".join(f"{key}=:{key}" for key in keys)
        rows = conn.execute(text(f"SELECT {','.join(keys)},{column} FROM {table} WHERE {column} IS NOT NULL"),
                            execution_options={"yield_per": 100})
        for *values, data in rows:
            if (new := reencrypt(data, context(*values))) is not None:
                conn.execute(text(f"UPDATE {table} SET {column}=:data WHERE {where}"),
                             dict(zip(keys, values)) | {"data": new})
                changed += 1
    return changed


def main() -> None:
    if os.environ.get("NOMOS_DATA_KEY_PREVIOUS", "") in ("", os.environ["NOMOS_DATA_KEY"]):
        raise SystemExit("Set NOMOS_DATA_KEY_PREVIOUS to the old key and NOMOS_DATA_KEY to the new one")
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        # The API and the worker would keep writing with the old key.
        if conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                             "AND usename IN ('nomos_app','nomos_worker')")).scalar_one():
            raise SystemExit("Stop the services first: docker compose stop api worker")
        rows = rotate_rows(conn)
    print(f"Re-encrypted {rows} values and {rotate_files()} files")


if __name__ == "__main__":
    main()
