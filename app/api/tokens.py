"""OAuth token inspection endpoints (debugging / manual ops).

- ``GET /tokens`` — return current token metadata (masked)
- ``POST /tokens/refresh`` — force a refresh using the stored refresh_token
- ``DELETE /tokens`` — wipe all stored tokens (manual reset)

Not protected. Keep this behind a reverse proxy or VPN in production.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AmoCRMToken
from app.db.session import get_session
from app.integrations.amocrm import oauth

router = APIRouter(prefix="/tokens", tags=["tokens"])


def _mask(token: str) -> str:
    if len(token) <= 16:
        return "***"
    return f"{token[:8]}...{token[-8:]}"


@router.get("")
async def get_token_info(session: AsyncSession = Depends(get_session)) -> dict[str, object]:
    """Return the current token row with access/refresh masked."""
    result = await session.execute(select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1))
    token = result.scalar_one_or_none()
    if token is None:
        raise HTTPException(status_code=404, detail="No token in DB")

    return {
        "id": token.id,
        "access_token": _mask(token.access_token),
        "refresh_token": _mask(token.refresh_token),
        "expires_at": token.expires_at.isoformat() if token.expires_at else None,
        "created_at": token.created_at.isoformat() if token.created_at else None,
    }


@router.post("/refresh")
async def refresh_token(session: AsyncSession = Depends(get_session)) -> dict[str, object]:
    """Force a token refresh using the stored refresh_token."""
    token = await oauth.refresh_access_token(session)
    return {
        "refreshed": True,
        "expires_at": token.expires_at.isoformat() if token.expires_at else None,
    }


@router.delete("")
async def delete_tokens(session: AsyncSession = Depends(get_session)) -> dict[str, object]:
    """Wipe all stored tokens. Use before running the auth-code exchange flow."""
    await oauth.delete_token(session)
    return {"deleted": True}
