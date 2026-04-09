"""Chat history fetching for AI prompt context.

Two sources, tried in parallel every time so we can pick the winner
empirically from real traffic:

1. **amoCRM UI timeline** — `GET /ajax/v3/leads/{lead_id}/events_timeline`
   Uses the Bearer access token. Items of type 89 are incoming, 90 outgoing.
   Not a public /api/v4 endpoint, but stable and requires no extra creds.

2. **amojo v2 custom-origin history** — `GET /v2/origin/custom/{scope_id}/chats/{conv_id}/history`
   Requires the v2 scope_id + secret (HMAC-SHA1 signing). Optional —
   if the v2 creds aren't configured we silently skip this source.

The public entry point ``fetch_chat_history`` logs a `history.compare`
line for every call so the project owner can see which source is richer
and eventually delete the loser.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
from email.utils import formatdate
from typing import Any

import httpx

from app.integrations.amocrm.client import rest_client, rest_headers
from app.settings import settings

logger = logging.getLogger(__name__)

AMOJO_BASE = "https://amojo.amocrm.ru"

HistoryMessage = dict[str, str]  # {"role": "user"|"assistant", "text": str}


# ────────────────────────────────────────────────────────────────────
# Source 1: amoCRM UI timeline
# ────────────────────────────────────────────────────────────────────

_TIMELINE_MESSAGE_TYPES = (89, 90)


def _timeline_extract_text(item: dict[str, Any]) -> str | None:
    data = item.get("data")
    if not isinstance(data, dict):
        return None
    msg = data.get("message")
    if isinstance(msg, dict) and msg.get("text"):
        return str(msg["text"])
    if data.get("text"):
        return str(data["text"])
    return None


async def fetch_from_timeline(
    *, access_token: str, lead_id: str, limit: int = 20
) -> list[HistoryMessage]:
    """Fetch chat history from the amoCRM UI timeline endpoint."""
    async with rest_client() as client:
        r = await client.get(
            f"/ajax/v3/leads/{lead_id}/events_timeline",
            headers={
                **rest_headers(access_token),
                "X-Requested-With": "XMLHttpRequest",
            },
            params={"limit": max(1, min(int(limit), 200))},
        )
        r.raise_for_status()
        data = r.json() if r.content else {}

    items = (data.get("_embedded") or {}).get("items") or []
    out: list[HistoryMessage] = []
    for item in reversed(items):  # API returns newest-first
        if not isinstance(item, dict):
            continue
        try:
            t = int(item.get("type"))
        except (TypeError, ValueError):
            continue
        if t not in _TIMELINE_MESSAGE_TYPES:
            continue
        text = _timeline_extract_text(item)
        if not text:
            continue
        role = "user" if t == 89 else "assistant"
        out.append({"role": role, "text": text})
    return out[-limit:]


# ────────────────────────────────────────────────────────────────────
# Source 2: amojo v2 custom-origin history (HMAC signed)
# ────────────────────────────────────────────────────────────────────


def _build_v2_signed_headers(*, method: str, path: str, body: bytes, secret: str) -> dict[str, str]:
    date = formatdate(timeval=None, usegmt=True)
    md5 = hashlib.md5(body).hexdigest().lower()
    canonical = "\n".join([method.upper(), md5, "application/json", date, path])
    sig = hmac.new(secret.encode(), canonical.encode(), hashlib.sha1).hexdigest().lower()
    return {
        "Date": date,
        "Content-Type": "application/json",
        "Content-MD5": md5,
        "X-Signature": sig,
        "Accept": "application/json",
    }


def _v2_items_from_response(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, dict):
        return []
    for key in ("history", "messages"):
        v = data.get(key)
        if isinstance(v, list):
            return v
    emb = data.get("_embedded")
    if isinstance(emb, dict):
        for key in ("messages", "history"):
            v = emb.get(key)
            if isinstance(v, list):
                return v
    return []


async def fetch_from_amojo(*, conversation_id: str, limit: int = 20) -> list[HistoryMessage]:
    """Fetch chat history from amojo v2 custom-origin API.

    Returns `[]` (with a warning log) if the v2 credentials aren't configured.
    """
    scope_id = settings.amojo_v2_scope_id
    secret = settings.amojo_v2_secret
    if not scope_id or not secret:
        logger.debug("history.amojo.skipped reason=creds_missing")
        return []

    path = f"/v2/origin/custom/{scope_id}/chats/{conversation_id}/history"
    headers = _build_v2_signed_headers(method="GET", path=path, body=b"", secret=secret)

    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(
            f"{AMOJO_BASE}{path}",
            headers=headers,
            params={"limit": max(1, min(int(limit), 100))},
        )

    if r.status_code not in (200, 204):
        logger.warning(
            "history.amojo.failed",
            extra={"status": r.status_code, "body": r.text[:200]},
        )
        return []
    if r.status_code == 204 or not r.content:
        return []

    try:
        data = r.json()
    except (ValueError, json.JSONDecodeError):
        return []

    out: list[HistoryMessage] = []
    for m in _v2_items_from_response(data)[-limit:]:
        if not isinstance(m, dict):
            continue
        msg = m.get("message") if isinstance(m.get("message"), dict) else m
        text = None
        if isinstance(msg, dict):
            text = msg.get("text") or msg.get("message") or msg.get("body")
        if not text:
            continue
        direction = str(m.get("type") or m.get("direction") or "").lower()
        sender = m.get("sender") or m.get("author") or {}
        sender_type = str((sender or {}).get("type") or "").lower()
        is_user = direction in {"incoming", "in"} or sender_type in {
            "external",
            "contact",
            "client",
            "customer",
        }
        out.append({"role": "user" if is_user else "assistant", "text": str(text)})
    return out


# ────────────────────────────────────────────────────────────────────
# Public entry point
# ────────────────────────────────────────────────────────────────────


async def fetch_chat_history(
    *,
    access_token: str,
    lead_id: str,
    conversation_id: str | None = None,
    limit: int = 20,
) -> list[HistoryMessage]:
    """Fetch history from both sources in parallel, log comparison, return the richer one.

    Winner logging: `history.compare timeline_n=X amojo_n=Y chosen=...`
    """
    timeline_task: asyncio.Task[list[HistoryMessage]] = asyncio.create_task(
        _safe(fetch_from_timeline(access_token=access_token, lead_id=lead_id, limit=limit))
    )
    amojo_task: asyncio.Task[list[HistoryMessage]] = asyncio.create_task(
        _safe(
            fetch_from_amojo(conversation_id=conversation_id, limit=limit)
            if conversation_id
            else _empty()
        )
    )

    timeline_hist, amojo_hist = await asyncio.gather(timeline_task, amojo_task)

    chosen = "timeline" if len(timeline_hist) >= len(amojo_hist) else "amojo"
    logger.info(
        "history.compare",
        extra={
            "lead_id": lead_id,
            "timeline_n": len(timeline_hist),
            "amojo_n": len(amojo_hist),
            "chosen": chosen,
        },
    )
    return timeline_hist if chosen == "timeline" else amojo_hist


async def _empty() -> list[HistoryMessage]:
    return []


async def _safe(awaitable: Any) -> list[HistoryMessage]:
    """Wrap an awaitable so exceptions become empty lists (with a warning log)."""
    try:
        return await awaitable
    except Exception as e:
        logger.warning("history.source.error", extra={"error": str(e)[:200]})
        return []
