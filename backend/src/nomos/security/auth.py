"""Opaque revocable bearer sessions and administrator-issued recovery tokens."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from hashlib import sha256
import os
import secrets
from threading import BoundedSemaphore, Lock
import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, text

from nomos.security.context import RequestContext
from nomos.security.delete import delete_account

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
# Unknown e-mails pay the same Argon2 cost as known ones, so timing does not reveal accounts.
DUMMY_HASH = password_hasher.hash(secrets.token_urlsafe(32))
# Each Argon2 call holds 64 MiB; cap concurrent calls so a login flood cannot exhaust memory.
argon2_slots = BoundedSemaphore(4)
SESSION_LIFETIME = timedelta(hours=12)
REMEMBERED_LIFETIME = timedelta(days=30)
LOGIN_WINDOW_SECONDS = 900
LOGIN_MAX_FAILURES = 5
LOGIN_TRACKED_EMAILS = 10_000
# ponytail: in-process limiter, assumes a single API process; move it to Postgres before scaling out.
login_failures: dict[str, list[float]] = {}
login_failures_lock = Lock()


@lru_cache(maxsize=1)
def auth_engine():
    return create_engine(os.environ["AUTH_DATABASE_URL"], pool_pre_ping=True)


def hash_secret(secret: str) -> str:
    return sha256(secret.encode()).hexdigest()


def hash_password(password: str) -> str:
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("Password must contain 12 to 1024 characters")
    return password_hasher.hash(password)


def _argon2(operation, *args):
    if not argon2_slots.acquire(timeout=1):
        raise HTTPException(status_code=503, detail="Authentication is busy, try again")
    try:
        return operation(*args)
    finally:
        argon2_slots.release()


def _recent_failures(email: str) -> list[float]:
    cutoff = time.monotonic() - LOGIN_WINDOW_SECONDS
    recent = [moment for moment in login_failures.pop(email, []) if moment > cutoff]
    if recent:
        login_failures[email] = recent
    return recent


def current_context(authorization: str | None = Header(default=None)) -> RequestContext:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization[7:]
    if len(token) < 32 or len(token) > 200:
        raise HTTPException(status_code=401, detail="Invalid session")
    with auth_engine().connect() as connection:
        row = connection.execute(text("""
            SELECT s.id,s.user_id FROM auth_session s JOIN app_user u ON u.id=s.user_id
            WHERE s.token_hash=:hash AND s.expires_at>now() AND u.active
        """), {"hash": hash_secret(token)}).one_or_none()
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid session")
    return RequestContext(user_id=row.user_id, session_id=row.id)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    remember: bool = False


class ResetRequest(BaseModel):
    token: str = Field(min_length=32, max_length=200)
    new_password: str = Field(min_length=12, max_length=1024)


class DeleteAccountRequest(BaseModel):
    password: str = Field(max_length=1024)


def _verified_user(email: str, password: str):
    """The active user's id, or None; wrong passwords count toward the same limit wherever they are typed."""
    # Count the attempt before verifying, so a parallel burst cannot pass the check together.
    with login_failures_lock:
        if len(login_failures) > LOGIN_TRACKED_EMAILS:
            for tracked in list(login_failures):
                _recent_failures(tracked)
        recent = _recent_failures(email)
        if len(recent) >= LOGIN_MAX_FAILURES:
            raise HTTPException(status_code=429, detail="Too many failed attempts, try again later")
        login_failures[email] = recent + [time.monotonic()]
    with auth_engine().connect() as connection:
        row = connection.execute(text("SELECT id,password_hash FROM app_user WHERE email=:email AND active"),
                                 {"email": email}).one_or_none()
    try:
        valid = _argon2(password_hasher.verify, row.password_hash if row else DUMMY_HASH, password)
        valid = bool(row) and valid
    except (VerifyMismatchError, VerificationError):
        valid = False
    if not valid:
        return None
    with login_failures_lock:
        login_failures.pop(email, None)
    return row.id


@router.post("/login")
def login(payload: LoginRequest) -> dict:
    user_id = _verified_user(str(payload.email).lower(), payload.password)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = secrets.token_urlsafe(32)
    session_id = uuid4()
    lifetime = REMEMBERED_LIFETIME if payload.remember else SESSION_LIFETIME
    with auth_engine().begin() as connection:
        connection.execute(text("""
            INSERT INTO auth_session(id,user_id,token_hash,expires_at)
            VALUES(:id,:user_id,:hash,:expires)
        """), {"id": session_id, "user_id": user_id, "hash": hash_secret(token),
                "expires": datetime.now(timezone.utc) + lifetime})
    return {"access_token": token, "token_type": "bearer", "expires_in": int(lifetime.total_seconds())}


@router.post("/logout")
def logout(context: RequestContext = Depends(current_context)) -> dict:
    with auth_engine().begin() as connection:
        connection.execute(text("DELETE FROM auth_session WHERE id=:id AND user_id=:user_id"),
                           {"id": context.session_id, "user_id": context.user_id})
    return {"status": "logged_out"}


@router.get("/me")
def me(context: RequestContext = Depends(current_context)) -> dict:
    with auth_engine().connect() as connection:
        row = connection.execute(text("SELECT id,email FROM app_user WHERE id=:id"),
                                 {"id": context.user_id}).mappings().one()
    return dict(row)


@router.post("/delete-account", status_code=204)
def remove_account(payload: DeleteAccountRequest, context: RequestContext = Depends(current_context)) -> None:
    # An open session is not enough: whoever finds the screen unlocked must not be able to erase everything.
    if _verified_user(me(context)["email"], payload.password) is None:
        raise HTTPException(status_code=403, detail="Senha incorreta.")
    delete_account(context)


@router.post("/reset-password")
def reset_password(payload: ResetRequest) -> dict:
    try:
        password_hash = _argon2(hash_password, payload.new_password)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    with auth_engine().begin() as connection:
        row = connection.execute(text("""
            SELECT id,user_id FROM password_reset_token
            WHERE token_hash=:hash AND used_at IS NULL AND expires_at>now()
            FOR UPDATE
        """), {"hash": hash_secret(payload.token)}).one_or_none()
        if row is None:
            raise HTTPException(status_code=400, detail="Invalid or expired reset token")
        connection.execute(text("UPDATE app_user SET password_hash=:password WHERE id=:id"),
                           {"password": password_hash, "id": row.user_id})
        connection.execute(text("UPDATE password_reset_token SET used_at=now() WHERE id=:id"), {"id": row.id})
        connection.execute(text("DELETE FROM auth_session WHERE user_id=:id"), {"id": row.user_id})
    return {"status": "password_reset"}
