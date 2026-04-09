"""Health check endpoint with DB ping."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/")
async def health(session: AsyncSession = Depends(get_session)) -> dict[str, object]:
    """Return `{status, db}` — `db` is `ok` if a `SELECT 1` succeeds."""
    try:
        result = await session.execute(text("SELECT 1"))
        _ = result.scalar()
        db_status = "ok"
    except Exception as e:
        logger.warning("health.db_failed", extra={"error": str(e)[:200]})
        db_status = "error"

    return {
        "status": "ok",
        "service": "chatbot-sales",
        "version": "0.2.0",
        "db": db_status,
    }
