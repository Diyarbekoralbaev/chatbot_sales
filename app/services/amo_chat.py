"""amojo (amoCRM chats) v1 API wrapper.

Confirmed working endpoint (from browser Network tab):
  POST https://amojo.amocrm.ru/v1/chats/{scope_id}/{chat_id}/messages?with_video=true&stand=v16

This module implements browser-matched payload sending.

Env:
- AMOJO_SCOPE_ID (required) - fixed for your account
- AMOJO_PERSONA_NAME (optional; default: 'Super admin')
- AMOJO_PERSONA_AVATAR (optional)
- AMOJO_USER_AGENT (optional; default Chrome UA)
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict

import httpx

from app.db.db import async_session_maker
from app.functions.amocrm_oauth import get_valid_access_token, refresh_access_token

logger = logging.getLogger(__name__)


DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/123.0.0.0 Safari/537.36"
)


def _amojo_headers(access_token: str) -> Dict[str, str]:
    """Headers for amojo request.

    In your account, browser requests to amojo use `X-Auth-Token` (not OAuth Bearer).
    We'll support both:
    - If AMOJO_X_AUTH_TOKEN is set -> send X-Auth-Token.
    - Otherwise -> fallback to OAuth Bearer.

    You can grab X-Auth-Token from Chrome DevTools -> Network on a successful request.
    """

    h: Dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "User-Agent": os.getenv("AMOJO_USER_AGENT", DEFAULT_UA),
    }

    x_auth = os.getenv("AMOJO_X_AUTH_TOKEN")
    if x_auth:
        h["X-Auth-Token"] = x_auth
        # These are present in browser calls and sometimes affect CORS/routing.
        origin = os.getenv("AMOJO_ORIGIN")
        referer = os.getenv("AMOJO_REFERER")
        if origin:
            h["Origin"] = origin
        if referer:
            h["Referer"] = referer
    else:
        h["Authorization"] = f"Bearer {access_token}"

    return h


def _amojo_url(*, scope_id: str, chat_id: str) -> str:
    return f"https://amojo.amocrm.ru/v1/chats/{scope_id}/{chat_id}/messages"


async def _post_message(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    scope_id: str,
    chat_id: str,
    payload: Dict[str, Any],
) -> httpx.Response:
    url = _amojo_url(scope_id=scope_id, chat_id=chat_id)
    params = {"with_video": "true", "stand": "v16"}
    return await client.post(
        url,
        headers=_amojo_headers(access_token),
        params=params,
        json=payload,
    )


async def send_amojo_message(
    *,
    access_token: str,
    chat_id: str,
    lead_id: int,
    recipient_id: str,
    crm_dialog_id: int,
    crm_contact_id: int,
    crm_account_id: int,
    text: str,
    silent: bool = False,
    priority: str = "low",
) -> bool:
    """Send message through amojo v1 chats API using the known working payload.

    IMPORTANT:
    - For some accounts amojo requires X-Auth-Token (from browser session) instead of OAuth Bearer.
      Set env AMOJO_X_AUTH_TOKEN to enable that mode.

    Returns True if message accepted.
    """

    scope_id = os.getenv("AMOJO_SCOPE_ID")
    if not scope_id:
        logger.error("AMOJO_SCOPE_ID is not set; cannot send amojo message.")
        return False

    persona_name = os.getenv("AMOJO_PERSONA_NAME", "Super admin")
    persona_avatar = os.getenv("AMOJO_PERSONA_AVATAR")

    payload: Dict[str, Any] = {
        "silent": silent,
        "priority": priority,
        "crm_entity": {"id": int(lead_id), "type": 2},
        "persona_name": persona_name,
        "persona_avatar": persona_avatar,
        "text": text,
        "recipient_id": recipient_id,
        "group_id": None,
        "crm_dialog_id": int(crm_dialog_id),
        "crm_contact_id": int(crm_contact_id),
        "crm_account_id": int(crm_account_id),
        "skip_link_shortener": False,
        "set_personalization": False,
    }

    # Remove Nones to mimic browser payload
    payload = {k: v for k, v in payload.items() if v is not None}

    async with httpx.AsyncClient(timeout=25) as client:
        r = await _post_message(
            client=client,
            access_token=access_token,
            scope_id=scope_id,
            chat_id=chat_id,
            payload=payload,
        )

        if r.status_code in (200, 201, 202):
            return True

        # If we're using X-Auth-Token mode, refreshing OAuth token won't help.
        if r.status_code == 401 and not os.getenv("AMOJO_X_AUTH_TOKEN"):
            logger.warning("amojo returned 401. Will refresh token and retry once.")
            async with async_session_maker() as session:
                await refresh_access_token(session)
                new_access_token = await get_valid_access_token(session)

            r2 = await _post_message(
                client=client,
                access_token=new_access_token,
                scope_id=scope_id,
                chat_id=chat_id,
                payload=payload,
            )

            if r2.status_code in (200, 201, 202):
                return True

            logger.error(
                "amojo send failed after retry. status=%s body=%s resp_headers=%s",
                r2.status_code,
                r2.text,
                dict(r2.headers),
            )
            return False

        logger.error(
            "amojo send failed. status=%s body=%s resp_headers=%s",
            r.status_code,
            r.text,
            dict(r.headers),
        )
        return False
