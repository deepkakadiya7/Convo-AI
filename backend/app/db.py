"""Async SQLAlchemy engine and session factory.

The same models run on PostgreSQL (production, via asyncpg) and SQLite
(local development and tests, via aiosqlite).
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None, connect_args: dict | None = None):
    url = url or settings.database_url
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs = {}
    return create_async_engine(
        url, connect_args=connect_args if connect_args is not None else settings.db_connect_args, **kwargs
    )


engine = make_engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def configure(url: str, connect_args: dict | None = None) -> None:
    """Re-point the module at a different database (used by tests)."""
    global engine, SessionLocal
    engine = make_engine(url, connect_args or {})
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def is_postgres() -> bool:
    return engine.dialect.name == "postgresql"


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def create_all() -> None:
    """Create tables. A pre-2.0 schema (calls without org_id, demo data only) is dropped first."""
    from sqlalchemy import inspect

    from . import models  # noqa: F401  (register tables)

    def _sync(conn):
        insp = inspect(conn)
        if insp.has_table("calls") and "org_id" not in {c["name"] for c in insp.get_columns("calls")}:
            for table in ("utterances", "callbacks", "calls", "knowledge_articles", "agents"):
                if insp.has_table(table):
                    conn.exec_driver_sql(f"DROP TABLE {table} CASCADE" if conn.dialect.name == "postgresql" else f"DROP TABLE {table}")
        Base.metadata.create_all(conn)

    async with engine.begin() as conn:
        await conn.run_sync(_sync)
