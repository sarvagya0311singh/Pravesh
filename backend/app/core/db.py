"""Async SQLAlchemy 2.0 engine and session factory (asyncpg driver).

The pool is small and survives Neon scaling to zero (Milestone 14, D-085): Neon closes idle
connections when its compute sleeps after 5 minutes, so every connection is checked before
use (pool_pre_ping) and replaced after 4 minutes anyway (pool_recycle). Opening a connection
may wait for Neon to wake (usually well under a second), hence the 15-second connect timeout.
"""

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings
from app.core.dburl import parse_database_url

CONNECT_TIMEOUT_SECONDS = 15
RECYCLE_SECONDS = 240

# Predictable constraint names, so later migrations can refer to them on any machine.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for all ORM models. Alembic reads `Base.metadata`."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def make_engine(database_url: str, **pool: Any) -> AsyncEngine:
    """An engine for DATABASE_URL as copied (Neon's postgresql://...?sslmode=require works)."""
    target = parse_database_url(database_url)
    return create_async_engine(
        target.url,
        connect_args={"timeout": CONNECT_TIMEOUT_SECONDS, **target.connect_args},
        hide_parameters=True,
        **pool,
    )


_settings = get_settings()
engine = make_engine(
    _settings.database_url,
    pool_pre_ping=True,
    pool_recycle=RECYCLE_SECONDS,
    pool_size=_settings.database_pool_size,
    max_overflow=_settings.database_max_overflow,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request."""
    async with SessionLocal() as session:
        yield session
