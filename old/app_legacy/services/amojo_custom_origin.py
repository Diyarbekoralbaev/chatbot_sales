"""amojo custom origin API (v2) wrapper.

Implements:
  POST https://amojo.amocrm.ru/v2/origin/custom/{scope_id}

This API requires request signing:
- Date: RFC 2822
- Content-Type: application/json
- Content-MD5: md5 of raw request body (lowercase hex)
- X-Signature: HMAC-SHA1 over canonical string with channel secret

Canonical string (per amoCRM docs example):
  METHOD\nMD5\nCONTENT_TYPE\nDATE\nPATH

Where PATH is the URL path portion, e.g.:
  /v2/origin/custom/<scope_id>

The secret key is the channel secret (from chats channel registration).

Env vars expected:
- AMOJO_V2_SCOPE_ID: scope_id for this channel
- AMOJO_V2_SECRET: secret key for signing
- AMOJO_V2_SENDER_ID / AMOJO_V2_SENDER_NAME: bot identity on integration side

Note:
- This module uses the v2 origin API and NOT the v1 chats/{scope}/... endpoint.
- Incoming webhooks won't be sent for imported (silent) bot messages.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
from email.utils import formatdate
from typing import Any, Dict, Optional, Tuple

import httpx

from app import config

logger = logging.getLogger(__name__)


AMOJO_BASE_URL = "https://amojo.amocrm.ru"
CONTENT_TYPE_JSON = "application/json"


def _rfc2822_now() -> str:
    # RFC 2822 date in GMT
    return formatdate(timeval=None, localtime=False, usegmt=True)


def _md5_hex(raw: bytes) -> str:
    return hashlib.md5(raw).hexdigest().lower()


def _signature_hmac_sha1_hex(secret: str, canonical: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha1).hexdigest()
    return digest.lower()


def build_signed_headers(*, method: str, path: str, body_bytes: bytes, secret: str, date: Optional[str] = None) -> Dict[str, str]:
    """Build required headers for amojo v2 custom origin request."""

    date_hdr = date or _rfc2822_now()
    md5_hdr = _md5_hex(body_bytes)

    canonical = "\n".join([
        method.upper(),
        md5_hdr,
        CONTENT_TYPE_JSON,
        date_hdr,
        path,
    ])

    signature = _signature_hmac_sha1_hex(secret, canonical)

    return {
        "Date": date_hdr,
        "Content-Type": CONTENT_TYPE_JSON,
        "Content-MD5": md5_hdr,
        "X-Signature": signature,
        "Accept": "application/json",
    }


def _json_dumps_compact(obj: Any) -> bytes:
    # Keep a stable compact body to match MD5/signature.
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def build_new_message_payload(
    *,
    conversation_id: str,
    msgid: str,
    text: str,
    sender_id: str,
    sender_name: str,
    receiver_id: str,
    receiver_name: str,
    receiver_ref_id: Optional[str] = None,
    silent: bool = True,
    timestamp: Optional[int] = None,
) -> Dict[str, Any]:
    ts = int(timestamp or time.time())
    sender: Dict[str, Any] = {
        "id": sender_id,
        "name": sender_name,
    }
    # If provided, ref_id should be the bot/user id from chats API registration.
    if config.AMOJO_V2_BOT_REF_ID:
        sender["ref_id"] = str(config.AMOJO_V2_BOT_REF_ID)

    receiver: Dict[str, Any] = {
        "id": receiver_id,
        "name": receiver_name,
    }
    if receiver_ref_id:
        receiver["ref_id"] = receiver_ref_id

    return {
        "event_type": "new_message",
        "payload": {
            "timestamp": ts,
            "msec_timestamp": int(time.time() * 1000),
            "msgid": msgid,
            "conversation_id": conversation_id,
            "sender": sender,
            "receiver": receiver,
            "message": {"type": "text", "text": text},
            "silent": bool(silent),
        },
    }


async def send_custom_origin_message(
    *,
    scope_id: str,
    secret: str,
    payload: Dict[str, Any],
    timeout: float = 10.0,
) -> Tuple[bool, Optional[httpx.Response]]:
    """Send a payload to amojo v2 custom origin API."""

    path = f"/v2/origin/custom/{scope_id}"
    url = f"{AMOJO_BASE_URL}{path}"

    body_bytes = _json_dumps_compact(payload)

    headers = build_signed_headers(method="POST", path=path, body_bytes=body_bytes, secret=secret)

    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(url, headers=headers, content=body_bytes)

    if r.status_code == 200:
        return True, r

    logger.error("amojo v2 origin send failed. status=%s body=%s", r.status_code, r.text)
    return False, r


async def send_bot_text_via_custom_origin(
    *,
    conversation_id: str,
    receiver_id: str,
    text: str,
    receiver_name: str = "Client",
    msgid: Optional[str] = None,
    silent: bool = True,
) -> bool:
    """Convenience wrapper using env vars for scope/secret/bot sender identity."""

    scope_id = config.AMOJO_V2_SCOPE_ID or os.getenv("AMOJO_V2_SCOPE_ID")
    secret = config.AMOJO_V2_SECRET or os.getenv("AMOJO_V2_SECRET")
    sender_id = os.getenv("AMOJO_V2_SENDER_ID", "my_int-bot")
    sender_name = os.getenv("AMOJO_V2_SENDER_NAME", "Bot")

    if not scope_id or not secret:
        logger.error("AMOJO_V2_SCOPE_ID/AMOJO_V2_SECRET are not set")
        return False

    payload = build_new_message_payload(
        conversation_id=conversation_id,
        msgid=msgid or f"bot-{int(time.time()*1000)}",
        text=text,
        sender_id=sender_id,
        sender_name=sender_name,
        receiver_id=receiver_id,
        receiver_name=receiver_name,
        receiver_ref_id=None,
        silent=silent,
    )

    ok, _ = await send_custom_origin_message(scope_id=scope_id, secret=secret, payload=payload)
    return ok


async def get_custom_origin_chat_history(
    *,
    scope_id: str,
    secret: str,
    conversation_id: str,
    limit: int = 20,
    timeout: float = 10.0,
) -> Tuple[bool, Optional[httpx.Response]]:
    """Fetch chat history from amojo v2 custom origin API.

    Endpoint (given by your provider):
      GET /v2/origin/custom/{scope_id}/chats/{conversation_id}/history

    Signing rules are the same as for message import.
    For GET requests, body is empty -> Content-MD5 is md5(b"").
    """

    path = f"/v2/origin/custom/{scope_id}/chats/{conversation_id}/history"
    url = f"{AMOJO_BASE_URL}{path}"

    body_bytes = b""
    headers = build_signed_headers(method="GET", path=path, body_bytes=body_bytes, secret=secret)

    params = {"limit": max(1, min(int(limit), 100))}

    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(url, headers=headers, params=params)

    if r.status_code in (200, 204):
        return True, r

    logger.error("amojo v2 origin history failed. status=%s body=%s", r.status_code, r.text)
    return False, r


async def get_chat_history_via_custom_origin(
    *,
    conversation_id: str,
    limit: int = 20,
    timeout: float = 10.0,
) -> Dict[str, Any]:
    """Convenience wrapper using env vars for scope/secret."""

    scope_id = config.AMOJO_V2_SCOPE_ID or os.getenv("AMOJO_V2_SCOPE_ID")
    secret = config.AMOJO_V2_SECRET or os.getenv("AMOJO_V2_SECRET")
    if not scope_id or not secret:
        raise RuntimeError("AMOJO_V2_SCOPE_ID/AMOJO_V2_SECRET are not set")

    ok, r = await get_custom_origin_chat_history(
        scope_id=scope_id,
        secret=secret,
        conversation_id=conversation_id,
        limit=limit,
        timeout=timeout,
    )
    if not ok or r is None:
        raise RuntimeError("Failed to fetch history")

    if r.status_code == 204 or not r.content:
        return {}

    return r.json()
