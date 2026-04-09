"""amoCRM OAuth token lifecycle (DB-backed).

Tokens live in the `amocrm_token` table. Only the row with the highest id
is considered active; refresh/upsert updates that row.

Public entry points:

- ``exchange_auth_code(session, code)``  — bootstrap from authorization code
- ``refresh_access_token(session)``       — rotate using stored refresh token
- ``get_valid_access_token(session)``     — return a fresh token, refreshing if near expiry
- ``delete_token(session)``               — remove the current token row
"""

from __future__ import annotations

import datetime
import logging
from typing import Any, cast

import httpx
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AmoCRMToken
from app.settings import TASHKENT_TZ, now_tashkent, settings

logger = logging.getLogger(__name__)

_TOKEN_URL_PATH = "/oauth2/access_token"
_REFRESH_MIN_TTL_SECONDS = 300  # refresh if expiring within 5 minutes


def _ensure_aware(dt: datetime.datetime | None) -> datetime.datetime | None:
    """Coerce naive datetimes to Tashkent timezone."""
    if dt is None:
        return None
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        return dt.replace(tzinfo=TASHKENT_TZ)
    return dt


async def _token_request(payload: dict[str, Any]) -> dict[str, Any]:
    """POST to /oauth2/access_token and surface errors cleanly."""
    url = f"{settings.amocrm_base_url}{_TOKEN_URL_PATH}"
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.post(url, json=payload)

    try:
        body = r.json()
    except ValueError:
        body = r.text

    if r.status_code >= 400:
        logger.error(
            "amocrm.oauth.token_request failed",
            extra={"status": r.status_code, "body": str(body)[:500]},
        )
        raise HTTPException(
            status_code=502,
            detail={"status": r.status_code, "body": body},
        )
    return r.json()


async def upsert_token(
    session: AsyncSession,
    *,
    access_token: str,
    refresh_token: str,
    expires_in: int,
) -> AmoCRMToken:
    """Create or update the current token row."""
    expires_at = _ensure_aware(now_tashkent() + datetime.timedelta(seconds=int(expires_in)))

    result = await session.execute(select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1))
    token = result.scalar_one_or_none()

    if token is None:
        token = AmoCRMToken(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
        )
        session.add(token)
        logger.info("amocrm.oauth.token_created", extra={"expires_at": str(expires_at)})
    else:
        token.access_token = access_token
        token.refresh_token = refresh_token
        token.expires_at = expires_at  # type: ignore[assignment]
        logger.info("amocrm.oauth.token_updated", extra={"expires_at": str(expires_at)})

    await session.commit()
    await session.refresh(token)
    return token


async def exchange_auth_code(session: AsyncSession, *, code: str) -> AmoCRMToken:
    """Bootstrap: exchange an OAuth authorization code for tokens."""
    data = await _token_request(
        {
            "client_id": settings.amocrm_client_id,
            "client_secret": settings.amocrm_client_secret,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.amocrm_redirect_uri,
        }
    )
    return await upsert_token(
        session,
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        expires_in=data["expires_in"],
    )


async def refresh_access_token(session: AsyncSession) -> AmoCRMToken:
    """Rotate the current access token using the stored refresh token."""
    result = await session.execute(select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1))
    token = result.scalar_one_or_none()
    if token is None:
        raise HTTPException(
            status_code=404,
            detail="No token in DB. Exchange auth code first.",
        )

    try:
        data = await _token_request(
            {
                "client_id": settings.amocrm_client_id,
                "client_secret": settings.amocrm_client_secret,
                "grant_type": "refresh_token",
                "refresh_token": token.refresh_token,
                "redirect_uri": settings.amocrm_redirect_uri,
            }
        )
    except HTTPException as e:
        detail = e.detail if isinstance(e.detail, dict) else {"status": None, "body": e.detail}
        upstream_status = detail.get("status")
        if upstream_status in (400, 401):
            logger.critical(
                "amocrm.oauth.refresh_token_invalid deleting stale token",
                extra={"upstream_status": upstream_status},
            )
            await session.execute(delete(AmoCRMToken).where(AmoCRMToken.id == token.id))
            await session.commit()
            raise HTTPException(
                status_code=401,
                detail={
                    "error": "refresh_token_invalid",
                    "upstream_status": upstream_status,
                    "upstream_body": detail.get("body"),
                },
            ) from e
        raise

    return await upsert_token(
        session,
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        expires_in=data["expires_in"],
    )


async def get_valid_access_token(
    session: AsyncSession,
    *,
    min_ttl_seconds: int = _REFRESH_MIN_TTL_SECONDS,
) -> str:
    """Return a non-expired access token, refreshing if needed."""
    result = await session.execute(select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1))
    token = result.scalar_one_or_none()
    if token is None:
        raise HTTPException(
            status_code=404,
            detail="No token in DB. Exchange auth code first.",
        )

    now = _ensure_aware(now_tashkent())
    expires_at = _ensure_aware(token.expires_at)
    assert now is not None

    if expires_at is None or expires_at <= now + datetime.timedelta(seconds=min_ttl_seconds):
        logger.info("amocrm.oauth.refresh_needed")
        token = await refresh_access_token(session)

    return cast(str, token.access_token)


async def delete_token(session: AsyncSession) -> None:
    """Delete all token rows. Used by manual /tokens DELETE."""
    await session.execute(delete(AmoCRMToken))
    await session.commit()
