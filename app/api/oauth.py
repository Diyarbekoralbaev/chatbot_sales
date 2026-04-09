"""amoCRM OAuth callback endpoint.

Flow:
1. In amoCRM Private Integration settings, set Redirect URI to:
     {AMOCRM_REDIRECT_URI}/oauth/callback
2. When you click "Authorize" amoCRM redirects the browser here with a `?code=...`.
3. This endpoint exchanges the code for tokens and stores them in the DB.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.integrations.amocrm import oauth

router = APIRouter(prefix="/oauth", tags=["oauth"])


@router.get("/callback")
async def oauth_callback(
    code: str = Query(..., description="Authorization code from amoCRM"),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Exchange authorization code for access + refresh tokens."""
    if not code:
        raise HTTPException(status_code=400, detail="Missing code parameter")

    token = await oauth.exchange_auth_code(session, code=code)
    return {
        "authorized": True,
        "expires_at": token.expires_at.isoformat() if token.expires_at else None,
    }
