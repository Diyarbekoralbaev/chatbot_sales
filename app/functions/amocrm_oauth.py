import datetime
from typing import Optional, cast

import httpx
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.config import (
    AMOCRM_CLIENT_ID,
    AMOCRM_CLIENT_SECRET,
    AMOCRM_REDIRECT_URI,
    AMOCRM_BASE_URL,
    now_tashkent,
    TASHKENT_TZ,
)
from app.models.amocrm_token import AmoCRMToken

# Configure logging
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(tags=["amocrm"])


def _ensure_aware(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
    """Best-effort: coerce a datetime into timezone-aware.

    Postgres TIMESTAMP(timezone=True) should come back tz-aware, but in some
    setups the driver can return naive datetimes. We normalize to avoid
    TypeError on comparisons.
    """
    if dt is None:
        return None
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        return dt.replace(tzinfo=TASHKENT_TZ)
    return dt


def _validate_oauth_config():
    missing = [
        name
        for name, val in [
            ("AMOCRM_CLIENT_ID", AMOCRM_CLIENT_ID),
            ("AMOCRM_CLIENT_SECRET", AMOCRM_CLIENT_SECRET),
            ("AMOCRM_REDIRECT_URI", AMOCRM_REDIRECT_URI),
            ("AMOCRM_BASE_URL", AMOCRM_BASE_URL),
        ]
        if not val
    ]
    if missing:
        raise HTTPException(
            status_code=500,
            detail=f"Missing amoCRM OAuth config in .env: {', '.join(missing)}",
        )


async def _token_request(payload: dict) -> dict:
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/oauth2/access_token"
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(url, json=payload)

    # Try to parse JSON body for better diagnostics; fall back to text.
    try:
        body = r.json()
    except Exception:
        body = r.text

    if r.status_code >= 400:
        logger.error(f"amoCRM token request failed. Status: {r.status_code}, Response: {r.text}")
        # Raise an HTTPException whose detail is a dict so callers can inspect
        # the upstream status and body reliably.
        raise HTTPException(
            status_code=502,
            detail={"status": r.status_code, "body": body},
        )
    return r.json()


async def upsert_token(
    session, *, access_token: str, refresh_token: str, expires_in: int
) -> AmoCRMToken:
    expires_at = now_tashkent() + datetime.timedelta(seconds=int(expires_in))
    expires_at = _ensure_aware(expires_at)

    existing = await session.execute(
        select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1)
    )
    token = existing.scalar_one_or_none()

    if token is None:
        token = AmoCRMToken(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
        )
        session.add(token)
        logger.info(f"Created new amoCRM token record. Expires at: {expires_at}")
    else:
        token.access_token = access_token
        token.refresh_token = refresh_token
        token.expires_at = expires_at
        logger.info(f"Updated existing amoCRM token record. Expires at: {expires_at}")

    await session.commit()
    await session.refresh(token)
    return token


async def exchange_auth_code(session, *, code: str) -> AmoCRMToken:
    _validate_oauth_config()
    logger.info("Exchanging authorization code for tokens...")
    data = await _token_request(
        {
            "client_id": AMOCRM_CLIENT_ID,
            "client_secret": AMOCRM_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": AMOCRM_REDIRECT_URI,
        }
    )
    return await upsert_token(
        session,
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        expires_in=data["expires_in"],
    )


async def refresh_access_token(session) -> AmoCRMToken:
    _validate_oauth_config()

    q = await session.execute(
        select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1)
    )
    token = q.scalar_one_or_none()
    if token is None:
        logger.error("No token found in DB to refresh.")
        raise HTTPException(status_code=404, detail="No token in DB. Exchange auth code first.")

    logger.info("Refreshing amoCRM access token using refresh_token...")

    try:
        data = await _token_request(
            {
                "client_id": AMOCRM_CLIENT_ID,
                "client_secret": AMOCRM_CLIENT_SECRET,
                "grant_type": "refresh_token",
                "refresh_token": token.refresh_token,
                "redirect_uri": AMOCRM_REDIRECT_URI,
            }
        )
    except HTTPException as e:
        # _token_request now returns detail as a dict with upstream status/body.
        detail = e.detail if isinstance(e.detail, dict) else {"status": None, "body": e.detail}
        upstream_status = detail.get("status")
        upstream_body = detail.get("body")

        if upstream_status in (400, 401):
            # Refresh token is invalid/revoked. Remove stale token to force
            # a manual re-auth and surface a clear error to callers.
            logger.critical("Refresh token is invalid or revoked. Deleting stored token and requesting re-auth.")
            try:
                await session.delete(token)
                await session.commit()
                logger.info("Deleted stale amoCRM token from DB.")
            except Exception:
                logger.exception("Failed to delete stale amoCRM token from DB.")

            # Raise a specific 401 so webhooks/handlers can react (notify admin/UI).
            raise HTTPException(status_code=401, detail={
                "error": "refresh_token_invalid",
                "upstream_status": upstream_status,
                "upstream_body": upstream_body,
            })
        # Otherwise re-raise as-is so caller sees the 502 diagnostic.
        raise e

    return await upsert_token(
        session,
        access_token=data["access_token"],
        refresh_token=data["refresh_token"],
        expires_in=data["expires_in"],
    )


async def get_valid_access_token(session, *, min_ttl_seconds: int = 300) -> str:
    """Return a non-expired access token, refreshing if needed.

    min_ttl_seconds: refresh if token expires sooner than this. Default is 5 minutes (300s).
    """
    q = await session.execute(
        select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1)
    )
    token = q.scalar_one_or_none()
    if token is None:
        logger.error("No token found in DB when requesting valid access token.")
        raise HTTPException(status_code=404, detail="No token in DB. Exchange auth code first.")

    now = _ensure_aware(now_tashkent())
    expires_at = _ensure_aware(token.expires_at)

    # Check if token is expired or about to expire
    if expires_at is None or expires_at <= now + datetime.timedelta(
        seconds=min_ttl_seconds
    ):
        logger.info("Token is expired or expiring soon. Initiating refresh.")
        token = await refresh_access_token(session)
    else:
        logger.debug("Existing token is valid.")

    return cast(str, cast(object, token.access_token))
