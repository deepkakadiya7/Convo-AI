"""Runtime configuration, read once from environment variables."""

from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

log = logging.getLogger("vaanidesk.config")


def _normalise_db_url(raw: str) -> tuple[str, dict]:
    """Turn a Neon/Render style URL into an async SQLAlchemy URL.

    asyncpg does not understand libpq options such as ``sslmode`` or
    ``channel_binding``, so they are stripped and SSL goes via connect_args.
    """
    url = raw.strip()
    connect_args: dict = {}
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://") or url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query))
        sslmode = query.pop("sslmode", None)
        query.pop("channel_binding", None)
        if sslmode and sslmode != "disable":
            connect_args["ssl"] = True
        url = urlunsplit(parts._replace(query=urlencode(query)))
    return url, connect_args


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    db_connect_args: dict
    secret_key: str
    token_ttl_hours: int
    demo_mode: bool
    seed_calls: int
    allow_signup: bool
    cors_origins: list[str]
    static_dir: str
    groq_api_key: str
    llm_base_url: str
    llm_model: str
    stt_model: str
    sarvam_api_key: str
    sarvam_model: str
    escalation_threshold: int = 70
    version: str = "2.0.0"

    @property
    def llm_enabled(self) -> bool:
        return bool(self.groq_api_key)


def load_settings() -> Settings:
    db_url, connect_args = _normalise_db_url(os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./vaanidesk.db"))
    secret = os.getenv("SECRET_KEY", "")
    if not secret:
        secret = secrets.token_urlsafe(48)
        log.warning("SECRET_KEY not set: a signing key is generated and stored in the database at startup")
    return Settings(
        database_url=db_url,
        db_connect_args=connect_args,
        secret_key=secret,
        token_ttl_hours=int(os.getenv("TOKEN_TTL_HOURS", "12")),
        demo_mode=_bool("DEMO_MODE", _bool("SEED_DEMO", True)),
        seed_calls=int(os.getenv("SEED_CALLS", "160")),
        allow_signup=_bool("ALLOW_SIGNUP", True),
        cors_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()],
        static_dir=os.getenv("STATIC_DIR", ""),
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        llm_model=os.getenv("LLM_MODEL", "llama-3.3-70b-versatile"),
        stt_model=os.getenv("STT_MODEL", "whisper-large-v3-turbo"),
        sarvam_api_key=os.getenv("SARVAM_API_KEY", ""),
        sarvam_model=os.getenv("SARVAM_MODEL", "saaras:v3"),
        escalation_threshold=int(os.getenv("ESCALATION_THRESHOLD", "70")),
    )


settings = load_settings()
