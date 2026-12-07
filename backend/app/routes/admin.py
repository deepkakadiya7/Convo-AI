"""Workspace administration: users and roles, API keys, settings, audit log."""

from __future__ import annotations

import secrets
import string

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from .. import db, services
from ..models import ROLES, ApiKey, AuditLog, Organization, User
from ..security import hash_password, is_admin, is_manager, new_api_key

router = APIRouter(prefix="/api", tags=["admin"])


class UserIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    role: str = Field(pattern="^(admin|supervisor|agent)$")
    team: str = Field("General", max_length=60)
    languages: list[str] = ["en-IN"]


class UserPatch(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    role: str | None = Field(None, pattern="^(admin|supervisor|agent)$")
    team: str | None = Field(None, max_length=60)
    languages: list[str] | None = None
    active: bool | None = None


class KeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class SettingsIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    escalation_threshold: int | None = Field(None, ge=30, le=95)
    assistant_name: str | None = Field(None, min_length=2, max_length=40)
    assistant_greeting: str | None = Field(None, min_length=10, max_length=400)
    dispositions: list[str] | None = Field(None, min_length=1, max_length=15)
    webhook_url: str | None = Field(None, max_length=500, pattern=r"^(https://.+)?$")
    webhook_secret: str | None = Field(None, max_length=200)


def _temp_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "Vd-" + "".join(secrets.choice(alphabet) for _ in range(10)) + "7"


# --------------------------------------------------------------------------- team

@router.get("/users")
async def list_users(user: User = Depends(is_manager)):
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(User).where(User.org_id == user.org_id).order_by(User.role, User.name))).scalars().all()
    return [services.user_dict(u) for u in rows]


@router.post("/users", status_code=201)
async def create_user(body: UserIn, admin: User = Depends(is_admin)):
    email = body.email.lower()
    temp = _temp_password()
    async with db.SessionLocal() as s:
        if (await s.execute(select(User.id).where(func.lower(User.email) == email))).first():
            raise HTTPException(409, "A user with this email already exists")
        u = User(org_id=admin.org_id, name=body.name.strip(), email=email, role=body.role, team=body.team or "General",
                 languages=body.languages or ["en-IN"], password_hash=hash_password(temp), must_change_password=True)
        s.add(u)
        await s.commit()
    await services.audit(admin.org_id, admin, "user.created", f"{u.name} <{u.email}> as {u.role}")
    return {"user": services.user_dict(u), "temporary_password": temp}


@router.patch("/users/{user_id}")
async def update_user(user_id: str, body: UserPatch, admin: User = Depends(is_admin)):
    async with db.SessionLocal() as s:
        u = await s.get(User, user_id)
        if not u or u.org_id != admin.org_id:
            raise HTTPException(404, "User not found")
        changes = body.model_dump(exclude_none=True)
        if u.is_seed and ("active" in changes or "role" in changes):
            raise HTTPException(403, "Built-in demo accounts can't be deactivated or re-roled. Create your own users to try this.")
        if u.id == admin.id and (changes.get("active") is False or changes.get("role", "admin") != "admin"):
            raise HTTPException(400, "You can't deactivate or demote yourself")
        if changes.get("role") and changes["role"] != "admin" and u.role == "admin":
            admins = (await s.execute(select(func.count()).select_from(User).where(
                User.org_id == admin.org_id, User.role == "admin", User.active.is_(True)))).scalar_one()
            if admins <= 1:
                raise HTTPException(400, "A workspace needs at least one active admin")
        for k, v in changes.items():
            setattr(u, k, v)
        if changes.get("active") is False:
            u.status = "offline"
        await s.commit()
    await services.audit(admin.org_id, admin, "user.updated", f"{u.email}: {changes}")
    return services.user_dict(u)


@router.post("/users/{user_id}/reset-password")
async def reset_password(user_id: str, admin: User = Depends(is_admin)):
    temp = _temp_password()
    async with db.SessionLocal() as s:
        u = await s.get(User, user_id)
        if not u or u.org_id != admin.org_id:
            raise HTTPException(404, "User not found")
        if u.is_seed:
            raise HTTPException(403, "Demo accounts keep their published password")
        u.password_hash = hash_password(temp)
        u.must_change_password = True
        await s.commit()
    await services.audit(admin.org_id, admin, "user.password_reset", u.email)
    return {"temporary_password": temp}


# --------------------------------------------------------------------------- API keys

@router.get("/api-keys")
async def list_keys(admin: User = Depends(is_admin)):
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(ApiKey).where(ApiKey.org_id == admin.org_id).order_by(ApiKey.created_at.desc()))).scalars().all()
    return [{"id": k.id, "name": k.name, "prefix": k.prefix, "created_at": services.aware(k.created_at),
             "last_used_at": services.aware(k.last_used_at), "revoked": k.revoked} for k in rows]


@router.post("/api-keys", status_code=201)
async def create_key(body: KeyIn, admin: User = Depends(is_admin)):
    raw, prefix, digest = new_api_key()
    async with db.SessionLocal() as s:
        active = (await s.execute(select(func.count()).select_from(ApiKey).where(ApiKey.org_id == admin.org_id, ApiKey.revoked.is_(False)))).scalar_one()
        if active >= 10:
            raise HTTPException(400, "Revoke an existing key first (limit 10)")
        k = ApiKey(org_id=admin.org_id, name=body.name, prefix=prefix, key_hash=digest, created_by=admin.id)
        s.add(k)
        await s.commit()
    await services.audit(admin.org_id, admin, "api_key.created", f"{body.name} ({prefix}...)")
    return {"id": k.id, "name": k.name, "prefix": prefix, "key": raw}


@router.delete("/api-keys/{key_id}", status_code=204)
async def revoke_key(key_id: str, admin: User = Depends(is_admin)):
    async with db.SessionLocal() as s:
        k = await s.get(ApiKey, key_id)
        if not k or k.org_id != admin.org_id:
            raise HTTPException(404, "Key not found")
        k.revoked = True
        await s.commit()
    await services.audit(admin.org_id, admin, "api_key.revoked", k.name)


# --------------------------------------------------------------------------- settings + audit

@router.get("/settings")
async def get_settings(user: User = Depends(is_manager)):
    async with db.SessionLocal() as s:
        org = await s.get(Organization, user.org_id)
    return services.org_dict(org)


@router.patch("/settings")
async def update_settings(body: SettingsIn, admin: User = Depends(is_admin)):
    changes = body.model_dump(exclude_none=True)
    async with db.SessionLocal() as s:
        org = await s.get(Organization, admin.org_id)
        if "name" in changes:
            org.name = changes.pop("name").strip()
        org.settings = {**services.org_settings(org), **changes}
        await s.commit()
    await services.audit(admin.org_id, admin, "settings.updated", ", ".join(sorted(body.model_dump(exclude_none=True))))
    return services.org_dict(org)


@router.get("/audit")
async def audit_log(admin: User = Depends(is_admin), limit: int = Query(100, ge=1, le=500)):
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(AuditLog).where(AuditLog.org_id == admin.org_id).order_by(AuditLog.created_at.desc()).limit(limit))).scalars().all()
    return [{"id": r.id, "user": r.user_name, "action": r.action, "detail": r.detail, "at": services.aware(r.created_at)} for r in rows]


@router.get("/roles")
async def roles():
    return {
        "roles": list(ROLES),
        "permissions": {
            "agent": ["Agent console", "Own calls and stats", "Knowledge base (read)", "Own callbacks"],
            "supervisor": ["Everything agents can do", "Live floor monitor and listen-in", "Coaching whispers", "All calls and analytics", "Knowledge base (edit)", "Callback queue"],
            "admin": ["Everything supervisors can do", "Users and roles", "API keys and integrations", "Workspace settings and webhooks", "Audit log"],
        },
    }
