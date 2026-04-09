"""Database session helpers.

Re-exports `async_session_maker` so call sites don't need to know about
`app.db.base`. Also provides a FastAPI dependency for injecting sessions.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import async_session_maker

__all__ = ["async_session_maker", "get_session"]


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a committed-per-request session."""
    async with async_session_maker() as session:
        yield session
