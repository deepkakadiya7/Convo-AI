"""Sign-up (creates a workspace), sign-in, demo access, profile and presence."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from .. import db, services
from ..config import settings
from ..models import STATUSES, Organization, User, utcnow
from ..security import create_token, current_user, hash_password, login_limiter, password_problem, verify_password
from ..seed import DEMO_SLUG, DEMO_USERS, seed_starter_kb, unique_slug

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignupIn(BaseModel):
    company: str = Field(min_length=2, max_length=120)
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class DemoIn(BaseModel):
    role: str = Field(pattern="^(admin|supervisor|agent)$")


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class StatusIn(BaseModel):
    status: str


async def session_payload(user: User) -> dict:
    async with db.SessionLocal() as s:
        org = await s.get(Organization, user.org_id)
    return {"token": create_token(user), "user": services.user_dict(user), "org": services.org_dict(org)}


@router.post("/signup", status_code=201)
async def signup(body: SignupIn, request: Request):
    if not settings.allow_signup:
        raise HTTPException(403, "Self-service sign-up is disabled on this deployment")
    if problem := password_problem(body.password):
        raise HTTPException(422, problem)
    if not login_limiter.check(f"signup:{request.client.host if request.client else '-'}"):
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    email = body.email.lower()
    async with db.SessionLocal() as s:
        if (await s.execute(select(User.id).where(func.lower(User.email) == email))).first():
            raise HTTPException(409, "An account with this email already exists")
        org = Organization(name=body.company.strip(), slug=await unique_slug(body.company), settings=dict(services.DEFAULT_ORG_SETTINGS))
        s.add(org)
        await s.flush()
        user = User(org_id=org.id, name=body.name.strip(), email=email, password_hash=hash_password(body.password),
                    role="admin", team="Management", languages=["en-IN"], last_login_at=utcnow())
        s.add(user)
        await s.commit()
        user = await s.get(User, user.id, populate_existing=True)
    await seed_starter_kb(org.id, org.name)
    await services.refresh_knowledge_index(org.id)
    await services.audit(org.id, user, "workspace.created", f"Workspace '{org.name}' created")
    return await session_payload(user)


@router.post("/login")
async def login(body: LoginIn, request: Request):
    email = body.email.lower()
    ip = request.client.host if request.client else "-"
    if not login_limiter.check(f"login:{email}") or not login_limiter.check(f"ip:{ip}"):
        raise HTTPException(429, "Too many sign-in attempts. Try again in a few minutes.")
    async with db.SessionLocal() as s:
        user = (await s.execute(select(User).where(func.lower(User.email) == email))).scalars().first()
        if not user or not verify_password(body.password, user.password_hash):
            raise HTTPException(401, "Incorrect email or password")
        if not user.active:
            raise HTTPException(403, "This account has been deactivated. Contact your administrator.")
        user.last_login_at = utcnow()
        await s.commit()
    await services.audit(user.org_id, user, "auth.login")
    return await session_payload(user)


@router.post("/demo")
async def demo_login(body: DemoIn):
    """One-click access to the demo workspace (no password typing needed)."""
    if not settings.demo_mode:
        raise HTTPException(404, "Demo workspace is disabled")
    uid = DEMO_USERS[body.role][0]
    async with db.SessionLocal() as s:
        user = await s.get(User, uid)
        org = await s.get(Organization, user.org_id) if user else None
        if not user or not org or org.slug != DEMO_SLUG:
            raise HTTPException(503, "Demo workspace is still being prepared, try again in a moment")
        user.active = True
        user.last_login_at = utcnow()
        await s.commit()
    return await session_payload(user)


@router.get("/me")
async def me(user: User = Depends(current_user)):
    async with db.SessionLocal() as s:
        org = await s.get(Organization, user.org_id)
    return {"user": services.user_dict(user), "org": services.org_dict(org)}


@router.post("/password")
async def change_password(body: PasswordIn, user: User = Depends(current_user)):
    if user.is_seed:
        raise HTTPException(403, "Demo accounts can't change their password")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if problem := password_problem(body.new_password):
        raise HTTPException(422, problem)
    async with db.SessionLocal() as s:
        u = await s.get(User, user.id)
        u.password_hash = hash_password(body.new_password)
        u.must_change_password = False
        await s.commit()
    await services.audit(user.org_id, user, "auth.password_changed")
    return {"ok": True}


@router.post("/status")
async def set_my_status(body: StatusIn, user: User = Depends(current_user)):
    if body.status not in STATUSES or body.status == "on_call":
        raise HTTPException(422, "Status must be available, wrap_up, break or offline")
    return await services.set_status(user.id, body.status)
