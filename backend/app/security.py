"""Authentication (password hashing, JWT) and role-based access control.

Roles, from most to least privileged:
  * admin       - everything, plus users, API keys, integrations, settings, audit log
  * supervisor  - the whole floor: live monitor, all calls, analytics, coaching, knowledge base
  * agent       - their own console, their own calls and stats, read-only knowledge base
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select

from . import db
from .config import settings
from .models import ApiKey, Organization, User, utcnow

_ITERATIONS = 210_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


def password_problem(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if password.lower() == password or not any(c.isdigit() for c in password):
        return "Use at least one uppercase letter and one number."
    return None


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user.id, "org": user.org_id, "role": user.role, "iat": now, "exp": now + timedelta(hours=settings.token_ttl_hours)}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=["HS256"])


async def user_from_token(token: str | None) -> User | None:
    if not token:
        return None
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        return None
    async with db.SessionLocal() as s:
        user = await s.get(User, payload.get("sub"))
    if not user or not user.active:
        return None
    return user


async def current_user(authorization: str | None = Header(None)) -> User:
    token = authorization.split(" ", 1)[1] if authorization and authorization.lower().startswith("bearer ") else None
    user = await user_from_token(token)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in or session expired", headers={"WWW-Authenticate": "Bearer"})
    return user


def require(*roles: str):
    async def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {' or '.join(roles)}")
        return user

    return dep


is_manager = require("admin", "supervisor")
is_admin = require("admin")


# ---------------------------------------------------------------- API keys (machine access)

def new_api_key() -> tuple[str, str, str]:
    """Returns (full_key, prefix, sha256_hash). Only the hash is stored."""
    raw = "vd_live_" + secrets.token_urlsafe(30)
    return raw, raw[:14], hashlib.sha256(raw.encode()).hexdigest()


async def org_from_api_key(x_api_key: str | None = Header(None)) -> Organization:
    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-API-Key header")
    digest = hashlib.sha256(x_api_key.encode()).hexdigest()
    async with db.SessionLocal() as s:
        key = (await s.execute(select(ApiKey).where(ApiKey.prefix == x_api_key[:14], ApiKey.revoked.is_(False)))).scalars().first()
        if not key or not hmac.compare_digest(key.key_hash, digest):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
        key.last_used_at = utcnow()
        await s.commit()
        org = await s.get(Organization, key.org_id)
    return org


# ---------------------------------------------------------------- brute-force protection

class RateLimiter:
    def __init__(self, limit: int, window_sec: int) -> None:
        self.limit, self.window = limit, window_sec
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


login_limiter = RateLimiter(limit=10, window_sec=300)
