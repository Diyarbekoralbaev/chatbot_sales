#!/usr/bin/env python
"""
API endpoint to get valid access token from database.

Endpoint: GET /api/amocrm/token
Response: { "access_token": "...", "expires_at": "...", "valid": true }
"""

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from app.db.get_db import SessionDep
from app.functions.amocrm_oauth import get_valid_access_token, refresh_access_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/amocrm", tags=["amocrm"])


@router.get("/token")
async def get_token(session: SessionDep):
    """
    Get a valid access token from database.

    Automatically refreshes token if it's expired or about to expire.

    Response:
    {
        "access_token": "eyJ0eXAi...",
        "expires_at": "2026-04-10T09:06:01",
        "valid": true,
        "message": "Token is fresh"
    }

    Raises:
        404: No token found in database (need to authenticate first)
        502: Failed to refresh token
        401: Refresh token is invalid
    """
    try:
        # This will refresh if needed
        token_str = await get_valid_access_token(session)

        # Get token details from DB
        from sqlalchemy import select
        from app.models.amocrm_token import AmoCRMToken

        q = await session.execute(
            select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1)
        )
        token = q.scalar_one()

        logger.info("Returning valid access token")

        return {
            "access_token": token_str,
            "expires_at": token.expires_at.isoformat() if token.expires_at else None,
            "valid": True,
            "message": "Token is fresh and ready to use"
        }

    except HTTPException as e:
        logger.error(f"Failed to get valid token: {e.detail}")
        raise
    except Exception as e:
        logger.exception(f"Unexpected error getting token: {e}")
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")


@router.post("/token/refresh")
async def refresh_token(session: SessionDep):
    """
    Manually refresh the access token.

    Use this if you want to force a refresh without waiting for auto-refresh.

    Response:
    {
        "access_token": "eyJ0eXAi...",
        "refresh_token": "def502...",
        "expires_at": "2026-04-10T09:06:01",
        "message": "Token refreshed successfully"
    }

    Raises:
        404: No token found in database
        502: Failed to refresh
        401: Refresh token is invalid/revoked
    """
    try:
        logger.info("Manual token refresh requested")
        token = await refresh_access_token(session)

        logger.info(f"Token refreshed successfully. New expires_at: {token.expires_at}")

        return {
            "access_token": token.access_token,
            "refresh_token": token.refresh_token[:50] + "...",  # Don't expose full refresh token
            "expires_at": token.expires_at.isoformat() if token.expires_at else None,
            "message": "Token refreshed successfully"
        }

    except HTTPException as e:
        logger.error(f"Failed to refresh token: {e.detail}")
        raise
    except Exception as e:
        logger.exception(f"Unexpected error refreshing token: {e}")
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")


@router.get("/token/status")
async def token_status(session: SessionDep):
    """
    Get token status without auto-refreshing.

    Useful to check if token needs refresh.

    Response:
    {
        "has_token": true,
        "is_expired": false,
        "is_expiring_soon": true,
        "expires_at": "2026-04-10T09:06:01",
        "time_until_expiry_seconds": 86400,
        "message": "Token expiring soon, consider refreshing"
    }
    """
    try:
        from sqlalchemy import select
        from app.models.amocrm_token import AmoCRMToken
        from app.config import now_tashkent
        import datetime

        q = await session.execute(
            select(AmoCRMToken).order_by(AmoCRMToken.id.desc()).limit(1)
        )
        token = q.scalar_one_or_none()

        if not token:
            logger.warning("No token found in database")
            return {
                "has_token": False,
                "is_expired": True,
                "is_expiring_soon": False,
                "expires_at": None,
                "time_until_expiry_seconds": 0,
                "message": "No token in database. Need to authenticate first."
            }

        now = now_tashkent()
        expires_at = token.expires_at

        # Ensure timezone aware
        if expires_at.tzinfo is None:
            from app.config import TASHKENT_TZ
            expires_at = expires_at.replace(tzinfo=TASHKENT_TZ)

        is_expired = now > expires_at
        time_until_expiry = (expires_at - now).total_seconds()
        is_expiring_soon = time_until_expiry < 300  # 5 minutes

        # Determine message
        if is_expired:
            message = "Token is EXPIRED! Refresh immediately."
        elif is_expiring_soon:
            message = f"Token expiring soon in {int(time_until_expiry)} seconds. Consider refreshing."
        else:
            message = "Token is valid and fresh."

        logger.info(f"Token status: expired={is_expired}, expiring_soon={is_expiring_soon}")

        return {
            "has_token": True,
            "is_expired": is_expired,
            "is_expiring_soon": is_expiring_soon,
            "expires_at": expires_at.isoformat(),
            "time_until_expiry_seconds": int(time_until_expiry) if time_until_expiry > 0 else 0,
            "message": message
        }

    except Exception as e:
        logger.exception(f"Error getting token status: {e}")
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")

