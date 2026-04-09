"""SQLAlchemy async engine + declarative base.

One engine, one `async_session_maker`. Everything DB-touching goes through here.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.settings import settings


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""


engine: AsyncEngine = create_async_engine(
    settings.database_url,
    pool_size=10,
    max_overflow=5,
)

async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


async def create_db_and_tables() -> None:
    """Create all tables registered on `Base.metadata`.

    Called from the FastAPI lifespan on startup. Idempotent.
    """
    # Import models so their table definitions are registered before create_all.
    from app.db import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
