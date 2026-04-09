"""amoCRM Chat API v1 send — the ONE working path.

Endpoint (reverse-engineered from Chrome DevTools on a live amoCRM manager reply):

    POST https://amojo.amocrm.ru/v1/chats/{amojo_account_id}/{chat_id}/messages
        ?with_video=true&stand=v16

Auth: `X-Auth-Token` header (NOT OAuth Bearer). This token is a browser
session token and must be manually captured from DevTools until the
auto-renew plumbing is built (see README → Edge cases → X-Auth-Token
expiration).

Why this path and not Chat API v2 custom-origin?
    Chat API v2 returns 400/352 "chat origin mismatch" when you try to
    reply into a chat owned by amoCRM's built-in Telegram integration.
    The v1 browser-session endpoint does not enforce origin isolation
    because it's authenticated as a manager, not a custom-channel integration.

Returns True on 2xx, False otherwise — this is treated as "did the send
land, yes/no" by the caller.
"""

from __future__ import annotations

import logging
from typing import Any

from app.integrations.amocrm.client import amojo_client, amojo_headers
from app.settings import settings

logger = logging.getLogger(__name__)


async def send_chat_message(
    *,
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
    """Send a chat message into an existing amoCRM chat.

    All the IDs come from the inbound webhook payload:

    - ``chat_id``       — `message[add][0][chat_id]` (amoCRM chat UUID)
    - ``lead_id``       — `message[add][0][element_id]`
    - ``recipient_id``  — `message[add][0][author][id]` (the client's amojo uuid)
    - ``crm_dialog_id`` — `message[add][0][talk_id]`
    - ``crm_contact_id``— `message[add][0][contact_id]`
    - ``crm_account_id``— `account[id]`
    """
    payload: dict[str, Any] = {
        "silent": silent,
        "priority": priority,
        "crm_entity": {"id": int(lead_id), "type": 2},
        "persona_name": settings.amojo_persona_name,
        "text": text,
        "recipient_id": recipient_id,
        "group_id": None,
        "crm_dialog_id": int(crm_dialog_id),
        "crm_contact_id": int(crm_contact_id),
        "crm_account_id": int(crm_account_id),
        "skip_link_shortener": False,
        "set_personalization": False,
    }
    if settings.amojo_persona_avatar:
        payload["persona_avatar"] = settings.amojo_persona_avatar

    # Mirror browser: drop None values
    payload = {k: v for k, v in payload.items() if v is not None}

    path = f"/v1/chats/{settings.amojo_scope_id}/{chat_id}/messages"
    params = {"with_video": "true", "stand": "v16"}

    async with amojo_client() as client:
        r = await client.post(path, params=params, json=payload, headers=amojo_headers())

    if r.status_code in (200, 201, 202):
        logger.info(
            "amocrm.chat.send ok",
            extra={"lead_id": lead_id, "chat_id": chat_id, "status": r.status_code},
        )
        return True

    logger.error(
        "amocrm.chat.send failed",
        extra={
            "lead_id": lead_id,
            "chat_id": chat_id,
            "status": r.status_code,
            "body": r.text[:500],
        },
    )
    return False
