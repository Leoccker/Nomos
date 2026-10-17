"""Case workspaces, memberships and metadata-only audit."""

import json
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text

from nomos.security.auth import auth_engine, current_context
from nomos.security.crypto import decrypt, encrypt
from nomos.security.context import RequestContext, audit, require_case, transaction
from nomos.security.delete import delete_case

router = APIRouter(prefix="/api/v1/cases", tags=["cases"])


class NewCase(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    is_confidential: bool = True


class CaseChanges(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    is_confidential: bool | None = None


class CaseProfile(BaseModel):
    client_name: str = Field(default="", max_length=180)
    opposing_party: str = Field(default="", max_length=180)
    area: str = Field(default="", max_length=80)
    process_number: str = Field(default="", max_length=60)
    notes: str = Field(default="", max_length=4000)


def _profile_context(case_id: UUID) -> bytes:
    return f"case_profile:{case_id}".encode()


def _client_name(case_id: UUID, ciphertext: bytes | None) -> str:
    # One unreadable profile must not break the whole case list.
    try:
        return json.loads(decrypt(ciphertext, _profile_context(case_id))).get("client_name", "") if ciphertext else ""
    except (InvalidTag, ValueError):
        return ""


class NewMember(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(editor|viewer)$")


@router.get("")
def list_cases(with_client: bool = False, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context) as conn:
        rows = conn.execute(text("""SELECT id,number,title,is_confidential,owner_id=:user AS is_owner,
            can_access_case(id,'editor') AS can_edit,created_at,updated_at,
            CASE WHEN :client THEN profile_ciphertext END AS profile_ciphertext
            FROM legal_case ORDER BY updated_at DESC"""), {"user": context.user_id, "client": with_client})
        cases = [dict(row) for row in rows.mappings()]
    for case in cases:
        ciphertext = case.pop("profile_ciphertext")
        if with_client:
            # Not audited per case: the user chose a quiet audit log over a profile.read event per listed case.
            case["client_name"] = _client_name(case["id"], ciphertext)
    return cases


@router.post("", status_code=201)
def create_case(payload: NewCase, context: RequestContext = Depends(current_context)) -> dict:
    if not payload.title.strip():
        raise HTTPException(422, "Case title cannot be blank")
    case_id = uuid4()
    with transaction(context=context, case_id=case_id) as conn:
        conn.execute(text("INSERT INTO legal_case(id,owner_id,title,is_confidential) VALUES(:id,:owner,:title,:conf)"),
                     {"id": case_id, "owner": context.user_id, "title": payload.title.strip(),
                      "conf": payload.is_confidential})
        conn.execute(text("INSERT INTO case_member(case_id,user_id,role) VALUES(:id,:user,'owner')"),
                     {"id": case_id, "user": context.user_id})
        # Read after the membership exists: RETURNING on the insert would fail the SELECT policy.
        number = conn.execute(text("SELECT number FROM legal_case WHERE id=:id"), {"id": case_id}).scalar_one()
        audit(conn, context, case_id, "case.create")
    return {"id": case_id, "number": number, "title": payload.title.strip(), "is_confidential": payload.is_confidential,
            "is_owner": True}


@router.get("/{case_id}")
def get_case(case_id: UUID, context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        audit(conn, context, case_id, "case.read")
        row = conn.execute(text("SELECT id,number,title,is_confidential,owner_id=:user AS is_owner,created_at,updated_at FROM legal_case WHERE id=:id"),
                           {"id": case_id, "user": context.user_id}).mappings().one()
        return dict(row)


@router.patch("/{case_id}")
def update_case(case_id: UUID, payload: CaseChanges, context: RequestContext = Depends(current_context)) -> dict:
    if payload.title is None and payload.is_confidential is None:
        raise HTTPException(422, "No changes supplied")
    if payload.title is not None and not payload.title.strip():
        raise HTTPException(422, "Case title cannot be blank")
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "owner")
        row = conn.execute(text("""UPDATE legal_case SET title=COALESCE(:title,title),
            is_confidential=COALESCE(:conf,is_confidential),updated_at=now()
            WHERE id=:id RETURNING id,number,title,is_confidential,updated_at"""),
                           {"id": case_id, "title": payload.title.strip() if payload.title else None,
                            "conf": payload.is_confidential}).mappings().one()
        audit(conn, context, case_id, "case.update")
        return dict(row)


@router.get("/{case_id}/perfil")
def get_profile(case_id: UUID, context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        audit(conn, context, case_id, "profile.read")
        ciphertext = conn.execute(text("SELECT profile_ciphertext FROM legal_case WHERE id=:id"), {"id": case_id}).scalar()
    stored = json.loads(decrypt(ciphertext, _profile_context(case_id))) if ciphertext else {}
    return CaseProfile(**stored).model_dump()


@router.put("/{case_id}/perfil")
def update_profile(case_id: UUID, payload: CaseProfile, context: RequestContext = Depends(current_context)) -> dict:
    profile = {key: value.strip() for key, value in payload.model_dump().items()}
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "owner")
        conn.execute(text("UPDATE legal_case SET profile_ciphertext=:c,updated_at=now() WHERE id=:id"),
                     {"id": case_id, "c": encrypt(json.dumps(profile).encode(), _profile_context(case_id))})
        audit(conn, context, case_id, "profile.update")
    return profile


@router.delete("/{case_id}", status_code=204)
def remove_case(case_id: UUID, context: RequestContext = Depends(current_context)) -> None:
    delete_case(context, case_id)


@router.get("/{case_id}/members")
def list_members(case_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        audit(conn, context, case_id, "member.list")
        rows = conn.execute(text("SELECT user_id,role,created_at FROM case_member ORDER BY created_at"))
        return [dict(row) for row in rows.mappings()]


@router.post("/{case_id}/members", status_code=201)
def add_member(case_id: UUID, payload: NewMember, context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "owner")
        # Logged before the lookup so failed e-mail probes also leave a trace.
        audit(conn, context, case_id, "member.lookup")
    with auth_engine().connect() as auth_conn:
        user_id = auth_conn.execute(text("SELECT id FROM app_user WHERE email=:email AND active"),
                                    {"email": str(payload.email).lower()}).scalar_one_or_none()
    if user_id is None:
        raise HTTPException(404, "User not found")
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "owner")
        conn.execute(text("INSERT INTO case_member(case_id,user_id,role) VALUES(:case,:user,:role)"),
                     {"case": case_id, "user": user_id, "role": payload.role})
        audit(conn, context, case_id, "member.add")
    return {"user_id": user_id, "role": payload.role}


@router.delete("/{case_id}/members/{user_id}", status_code=204)
def remove_member(case_id: UUID, user_id: UUID, context: RequestContext = Depends(current_context)) -> None:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "owner")
        owner = conn.execute(text("SELECT owner_id FROM legal_case WHERE id=:id"), {"id": case_id}).scalar_one()
        if user_id == owner:
            raise HTTPException(400, "Owner cannot be removed")
        result = conn.execute(text("DELETE FROM case_member WHERE case_id=:case AND user_id=:user"),
                              {"case": case_id, "user": user_id})
        if not result.rowcount:
            raise HTTPException(404, "Member not found")
        audit(conn, context, case_id, "member.remove")


@router.get("/{case_id}/auditoria")
def case_audit(case_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "owner")
        rows = conn.execute(text("SELECT id,actor_id,operation,outcome,created_at FROM audit_event "
                                 "WHERE case_id=:id ORDER BY created_at DESC LIMIT 200"), {"id": case_id})
        events = [dict(row) for row in rows.mappings()]
        audit(conn, context, case_id, "audit.read")
        return events
