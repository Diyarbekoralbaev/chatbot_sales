"""
Send messages through AmoCRM Chat API v2 (custom origin).

Uses X-Signature authentication (HMAC-SHA1).
No access tokens needed — only secret_key + scope_id.
"""

import hashlib
import hmac
import json
import logging
import os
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
    conversation_id: str,
    sender_id: str,
    sender_name: str,
    receiver_id: str,
    receiver_name: str,
    message_text: str,
    silent: bool = False,
    msgid_prefix: str = "msg",
) -> Optional[Dict[str, Any]]:
    """
    Send a message from bot to client through AmoCRM Chat API v2.
    
    Args:
        conversation_id: Chat ID on integration side (from webhook chat_id)
        sender_id: Bot's internal ID
        sender_name: Bot display name
        receiver_id: Client's external ID (from webhook author.id)
        receiver_name: Client's display name
        message_text: Message text
        silent: If True, don't create notification/unsorted
        msgid_prefix: Prefix for generating unique msgid
    
    Returns:
        Response dict if successful, None if failed
    """
    scope_id, secret, bot_ref_id = _load_v2_config()
    
    if not all([scope_id, secret, bot_ref_id]):
        logger.error("Cannot send message: v2 config incomplete")
        return None
    
    payload = {
        "event_type": "new_message",
        "payload": {
            "timestamp": int(time()),
            "msec_timestamp": int(time() * 1000),
            "msgid": f"{msgid_prefix}-{int(time())}",
            "conversation_id": conversation_id,
            "sender": {
                "id": sender_id,
                "name": sender_name,
                "ref_id": bot_ref_id,
            },
            "receiver": {
                "id": receiver_id,
                "name": receiver_name,
            },
            "message": {
                "type": "text",
                "text": message_text,
            },
            "silent": silent,
        },
    }
    
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{scope_id}"
    headers = _build_signed_headers("POST", path, body, secret)
    
    url = f"https://amojo.amocrm.ru{path}"
    
    logger.debug(
        "Sending message to chat: conversation_id=%s, message=%s",
        conversation_id,
        message_text[:100],
    )
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, content=body, headers=headers)
        
        if response.status_code == 200:
            result = response.json()
            logger.info(
                "Message sent successfully. conversation_id=%s, msgid=%s",
                conversation_id,
                result.get("new_message", {}).get("msgid"),
            )
            return result
        else:
            logger.error(
                "Failed to send message. status=%d, response=%s",
                response.status_code,
                response.text,
            )
            return None
    except Exception as e:
        logger.exception("Exception while sending message: %s", e)
        return None


async def send_message_reply(
    *,
    conversation_id: str,
    client_id: str,
    client_name: str,
    message_text: str,
    silent: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Convenience wrapper for sending a message as bot to client.
    
    Uses sensible defaults for sender info.
    """
    sender_id = os.getenv("AMOJO_V2_SENDER_ID", "umarai-bot-001")
    sender_name = os.getenv("AMOJO_V2_SENDER_NAME", "UmarAI Bot")
    
    return await send_message(
        conversation_id=conversation_id,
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
) -> Optional[str]:
    """
    Create a new chat via AmoCRM Chat API v2.

    This must be done BEFORE sending messages!

    Args:
        conversation_id: Unique conversation ID on integration side
        bot_ref_id: Bot reference ID (optional, uses env if not provided)

    Returns:
        Chat ID if successful, None if failed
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
            "ref_id": bot_ref_id
        }
    }

    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{scope_id}/chats"
    headers = _build_signed_headers("POST", path, body, secret)

    url = f"https://amojo.amocrm.ru{path}"

    logger.debug(
        "Creating chat: conversation_id=%s, bot_ref_id=%s",
        conversation_id,
        bot_ref_id,
    )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, content=body, headers=headers)

        if response.status_code == 200:
            result = response.json()
            chat_id = result.get("id")
            logger.info(
                "Chat created successfully. conversation_id=%s, chat_id=%s",
                conversation_id,
                chat_id,
            )
            return chat_id
        else:
            logger.error(
                "Failed to create chat. status=%d, response=%s",
                response.status_code,
                response.text,
            )
            return None
    except Exception as e:
        logger.exception("Exception while creating chat: %s", e)
        return None
