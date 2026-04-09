"""
Send messages through AmoCRM Chat API v2 (custom origin).

Uses X-Signature authentication (HMAC-SHA1).
No access tokens needed — only secret_key + scope_id.

Payload shape mirrors the working reference implementation:
- conversation_ref_id: stable chat id (amoCRM side) — REQUIRED to route reply
  into the existing conversation instead of spawning a ghost chat.
- conversation_id: new UUID per message.
- msgid: new UUID per message (prevents dedup collisions).
- source.external_id: channel code from the custom origin registration.
"""

import hashlib
import hmac
import json
import logging
import os
import uuid
from email.utils import formatdate
from time import time
from typing import Any, Dict, Optional

import httpx

logger = logging.getLogger(__name__)


def _load_v2_config() -> tuple:
    """Load v2 config from env."""
    scope_id = os.getenv("AMOJO_V2_SCOPE_ID")
    secret = os.getenv("AMOJO_V2_SECRET")
    bot_ref_id = os.getenv("AMOJO_V2_BOT_REF_ID")

    if not all([scope_id, secret, bot_ref_id]):
        logger.warning(
            "AmoCRM v2 config incomplete. scope_id=%s, secret=%s, bot_ref_id=%s",
            "set" if scope_id else "unset",
            "set" if secret else "unset",
            "set" if bot_ref_id else "unset",
        )

    return scope_id, secret, bot_ref_id


def _build_signed_headers(method: str, path: str, body: bytes, secret: str) -> Dict[str, str]:
    """
    Build signed headers for AmoCRM Chat API v2.

    Returns: {Date, Content-Type, Content-MD5, X-Signature}
    """
    md5_hash = hashlib.md5(body).hexdigest().lower()
    date = formatdate(timeval=None, usegmt=True)
    content_type = "application/json"

    # String to sign
    str_to_sign = "\n".join([
        method.upper(),
        md5_hash,
        content_type,
        date,
        path,
    ])

    # HMAC-SHA1 signature
    signature = hmac.new(
        secret.encode(),
        str_to_sign.encode(),
        hashlib.sha1
    ).hexdigest().lower()

    return {
        "Date": date,
        "Content-Type": content_type,
        "Content-MD5": md5_hash,
        "X-Signature": signature,
    }


async def send_message(
    *,
    conversation_ref_id: str,
    sender_id: str,
    sender_name: str,
    receiver_id: Optional[str],
    receiver_name: Optional[str],
    message_text: str,
    silent: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Send a message from bot to client through AmoCRM Chat API v2.

    Args:
        conversation_ref_id: STABLE amoCRM chat id (from inbound webhook `chat_id`).
            This is what binds the reply to the existing conversation.
        sender_id: Bot's internal UUID (your side).
        sender_name: Bot display name.
        receiver_id: Client's external UUID (your side).
        receiver_name: Client's display name.
        message_text: Message text.
        silent: If True, don't create notification/unsorted.

    Returns:
        Response dict if successful, None if failed.
    """
    scope_id, secret, bot_ref_id = _load_v2_config()

    if not all([scope_id, secret, bot_ref_id]):
        logger.error("Cannot send message: v2 config incomplete")
        return None

    source_external_id = os.getenv("AMOJO_V2_SOURCE_EXTERNAL_ID")

    now_ts = int(time())
    now_ms = int(time() * 1000)

    payload_inner: Dict[str, Any] = {
        "timestamp": now_ts,
        "msec_timestamp": now_ms,
        "msgid": str(uuid.uuid4()),
        # NEW unique id per message; amojo uses conversation_ref_id for routing
        "conversation_id": str(uuid.uuid4()),
        "conversation_ref_id": conversation_ref_id,
        "sender": {
            "id": sender_id,
            "ref_id": bot_ref_id,
            "name": sender_name,
        },
        "message": {
            "type": "text",
            "text": message_text,
        },
        "silent": silent,
    }

    if source_external_id:
        payload_inner["source"] = {"external_id": source_external_id}

    if receiver_id:
        payload_inner["receiver"] = {
            "id": receiver_id,
            "name": receiver_name or "Unknown",
        }

    payload = {
        "event_type": "new_message",
        "payload": payload_inner,
    }

    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{scope_id}"
    headers = _build_signed_headers("POST", path, body, secret)

    url = f"https://amojo.amocrm.ru{path}"

    logger.info(
        "amojo v2 send -> conversation_ref_id=%s msgid=%s text=%r",
        conversation_ref_id,
        payload_inner["msgid"],
        message_text[:200],
    )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, content=body, headers=headers)

        if response.status_code == 200:
            result = response.json()
            logger.info(
                "amojo v2 send OK. conversation_ref_id=%s response=%s",
                conversation_ref_id,
                result,
            )
            return result
        else:
            logger.error(
                "amojo v2 send FAILED. status=%d body=%s response=%s",
                response.status_code,
                body.decode('utf-8', errors='replace'),
                response.text,
            )
            return None
    except Exception as e:
        logger.exception("Exception while sending amojo v2 message: %s", e)
        return None


async def send_message_reply(
    *,
    conversation_ref_id: str,
    client_id: str,
    client_name: str,
    message_text: str,
    silent: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Convenience wrapper for sending a bot reply to a client.

    Args:
        conversation_ref_id: Stable amoCRM chat id from the inbound webhook.
        client_id: Client's sender_id from inbound webhook (used as receiver.id).
        client_name: Client display name.
        message_text: Reply text.
    """
    sender_id = os.getenv("AMOJO_V2_SENDER_ID", "umarai-bot-001")
    sender_name = os.getenv("AMOJO_V2_SENDER_NAME", "UmarAI Bot")

    return await send_message(
        conversation_ref_id=conversation_ref_id,
        sender_id=sender_id,
        sender_name=sender_name,
        receiver_id=client_id,
        receiver_name=client_name,
        message_text=message_text,
        silent=silent,
    )


async def create_chat(
    *,
    conversation_id: str,
    bot_ref_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Create a new chat via AmoCRM Chat API v2.

    Only used when you own the channel end-to-end (custom origin you created
    from scratch). For replying into chats that arrived via inbound webhook,
    DO NOT call this — just use the webhook's chat_id as conversation_ref_id.

    Args:
        conversation_id: Unique conversation id on integration side (UUID).
        bot_ref_id: Bot reference id (optional, uses env).

    Returns:
        {"id": chat_id, "user": {"id": ...}} on success, None on failure.
    """
    scope_id, secret, default_bot_ref = _load_v2_config()

    if not all([scope_id, secret]):
        logger.error("Cannot create chat: v2 config incomplete")
        return None

    bot_ref_id = bot_ref_id or default_bot_ref
    if not bot_ref_id:
        logger.error("Cannot create chat: bot_ref_id not provided")
        return None

    payload = {
        "conversation_id": conversation_id,
        "user": {
            "ref_id": bot_ref_id,
        },
    }

    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{scope_id}/chats"
    headers = _build_signed_headers("POST", path, body, secret)

    url = f"https://amojo.amocrm.ru{path}"

    logger.info(
        "amojo v2 create_chat -> conversation_id=%s bot_ref_id=%s",
        conversation_id,
        bot_ref_id,
    )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, content=body, headers=headers)

        if response.status_code == 200:
            result = response.json()
            logger.info("amojo v2 create_chat OK. result=%s", result)
            return result
        else:
            logger.error(
                "amojo v2 create_chat FAILED. status=%d response=%s",
                response.status_code,
                response.text,
            )
            return None
    except Exception as e:
        logger.exception("Exception while creating chat: %s", e)
        return None


async def attach_chat_to_contact(
    *,
    access_token: str,
    chat_id: str,
    contact_id: int,
) -> Optional[Dict[str, Any]]:
    """
    Attach a created chat to an amoCRM contact via REST v4.

    Required step (per the reference implementation) after create_chat when
    you are bootstrapping a new conversation end-to-end. Uses OAuth token.

    POST /api/v4/contacts/chats with body [{contact_id, chat_id}]
    """
    from app.config import AMOCRM_BASE_URL

    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/contacts/chats"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    body = [{"contact_id": int(contact_id), "chat_id": chat_id}]

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=headers, json=body)

        if response.status_code in (200, 201):
            result = response.json() if response.content else {}
            logger.info(
                "attach_chat_to_contact OK. chat_id=%s contact_id=%s result=%s",
                chat_id, contact_id, result,
            )
            return result
        else:
            logger.error(
                "attach_chat_to_contact FAILED. status=%d response=%s",
                response.status_code, response.text,
            )
            return None
    except Exception as e:
        logger.exception("Exception while attaching chat to contact: %s", e)
        return None
