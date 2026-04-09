"""amoCRM Chats/Talks outgoing message helpers.

amoCRM chat APIs can vary by source/channel. This module provides a small,
well-logged wrapper with a couple of common endpoint candidates.

To finalize this for your account, we need one real outgoing request shape
(from amoCRM docs for your channel) or one successful manual call I can mirror.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional

import httpx

from app.config import AMOCRM_BASE_URL

logger = logging.getLogger(__name__)


def _amo_headers(access_token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


async def send_chat_message(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    lead_id: str,
    text: str,
    sender_user_id: Optional[int] = None,
) -> bool:
    """Send a message back to the customer.

    This tries a couple of common amoCRM endpoints used for chats/talks.

    Returns True if any attempt succeeds.

    Note: The correct endpoint for your integration depends on the chat source
    (Instagram/WhatsApp/Telegram, etc.). If all attempts fail, check logs.
    """

    base = AMOCRM_BASE_URL.rstrip("/")
    headers = _amo_headers(access_token)

    # Candidate A: add a note (works everywhere, but it's internal, not truly chat)
    # Keeping it as last-resort fallback.

    # Candidate B: talks endpoint (some accounts)
    # POST /api/v4/leads/{id}/talks

    # Candidate C: chats messages endpoint (amoCRM Chats)
    # POST /api/v4/chats/messages

    candidates = []

    # Talks candidate
    candidates.append(
        (
            f"{base}/api/v4/leads/{lead_id}/talks",
            {
                "text": text,
                **({"created_by": sender_user_id} if sender_user_id is not None else {}),
            },
        )
    )

    # Chats candidate (generic)
    candidates.append(
        (
            f"{base}/api/v4/chats/messages",
            {
                "entity_type": "leads",
                "entity_id": int(lead_id),
                "message": {"text": text},
            },
        )
    )

    last_error: Optional[str] = None

    for url, payload in candidates:
        try:
            r = await client.post(url, headers=headers, json=payload)
            if r.status_code in (200, 201, 202, 204):
                logger.info("Sent chat message successfully via %s", url)
                return True

            last_error = f"url={url} status={r.status_code} body={r.text}"
            logger.warning("Chat send attempt failed: %s", last_error)
        except httpx.HTTPError as e:
            last_error = f"url={url} error={e!r}"
            logger.warning("Chat send attempt errored: %s", last_error)

    logger.error("Failed to send chat message for lead_id=%s. Last error=%s", lead_id, last_error)
    return False


def _amojo_headers(access_token: str) -> Dict[str, str]:
    # amojo uses Bearer access token as well
    return {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


async def send_chat_message_amojo(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    lead_id: str,
    text: str,
    chat_id: str,
    scope_id: str,
    recipient_id: str,
    crm_account_id: int,
    crm_contact_id: int,
    crm_dialog_id: int,
    silent: bool = False,
    priority: str = "low",
    persona_name: str = "Super admin",
    persona_avatar: str | None = None,
) -> bool:
    """Send a message back to the customer via amojo Chats API.

    Based on a confirmed working browser request:
      POST https://amojo.amocrm.ru/v1/chats/{scope_id}/{chat_id}/messages

    Required fields (observed):
    - crm_account_id, crm_contact_id, crm_dialog_id
    - crm_entity {id, type}
    - recipient_id
    - text

    Returns True on success.
    """

    url = f"https://amojo.amocrm.ru/v1/chats/{scope_id}/{chat_id}/messages"
    payload: Dict[str, object] = {
        "silent": silent,
        "priority": priority,
        "crm_entity": {"id": int(lead_id), "type": 2},  # 2 == lead
        "persona_name": persona_name,
        "group_id": None,
        "persona_avatar": persona_avatar,
        "set_personalization": False,
        "skip_link_shortener": False,
        "crm_account_id": int(crm_account_id),
        "crm_contact_id": int(crm_contact_id),
        "crm_dialog_id": int(crm_dialog_id),
        "recipient_id": recipient_id,
        "text": text,
    }

    # Remove None fields to mimic browser payload closer
    payload = {k: v for k, v in payload.items() if v is not None}

    try:
        r = await client.post(url, headers=_amojo_headers(access_token), params={"with_video": "true", "stand": "v16"}, json=payload)
        if r.status_code in (200, 201, 202):
            logger.info("Sent chat message via amojo successfully. lead_id=%s chat_id=%s", lead_id, chat_id)
            return True

        logger.error(
            "amojo send failed. status=%s body=%s url=%s",
            r.status_code,
            r.text,
            url,
        )
        return False
    except httpx.HTTPError:
        logger.exception("amojo send raised http error. url=%s", url)
        return False
