"""amoCRM UI timeline API helper.

This is NOT a public /api/v4 endpoint. It's used by amoCRM web UI:
  GET /ajax/v3/leads/{lead_id}/events_timeline

It conveniently contains chat messages (types 89 and 90) with full text.

Auth:
- Uses standard amoCRM OAuth Bearer token.

Why we use it:
- In some accounts /api/v4/leads/{id}/events and /api/v4/chats/messages return 404.
- This endpoint still works and contains the chat history.

Returned history format:
- List[{'role': 'user'|'assistant', 'text': str}]

"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

import httpx

from app.config import AMOCRM_BASE_URL

logger = logging.getLogger(__name__)


def _headers(access_token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
    }


def _extract_message_text(item: Dict[str, Any]) -> str | None:
    data = item.get("data")
    if not isinstance(data, dict):
        return None

    # message may be duplicated in data['message']['text'] and data['text']
    msg = data.get("message")
    if isinstance(msg, dict):
        text = msg.get("text")
        if text:
            return str(text)

    text2 = data.get("text")
    if text2:
        return str(text2)

    return None


def _is_incoming(item: Dict[str, Any]) -> bool:
    """Heuristic based on timeline event type.

    From your sample:
    - type 89: incoming from external/contact or bot in channel
    - type 90: outgoing from amoCRM user

    We'll treat 89 as 'user', 90 as 'assistant'.
    """
    t = item.get("type")
    try:
        t_int = int(t)
    except Exception:
        return False
    return t_int == 89


async def fetch_lead_chat_history_from_timeline(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    lead_id: str,
    limit: int = 20,
) -> List[Dict[str, str]]:
    """Fetch chat messages from lead timeline.

    The endpoint default returns a lot of items. We'll filter only chat messages.
    """

    base = (AMOCRM_BASE_URL or "").rstrip("/")
    if not base:
        raise RuntimeError("AMOCRM_BASE_URL is not set")

    url = f"{base}/ajax/v3/leads/{lead_id}/events_timeline"
    params = {"limit": max(1, min(int(limit), 200))}

    r = await client.get(url, headers=_headers(access_token), params=params)
    r.raise_for_status()
    data = r.json() if r.content else {}

    embedded = data.get("_embedded") or {}
    items = embedded.get("items") or []

    out: List[Dict[str, str]] = []

    # UI returns newest first. We want chronological.
    for item in reversed(items):
        if not isinstance(item, dict):
            continue

        # Only message events
        try:
            t_int = int(item.get("type"))
        except Exception:
            continue
        if t_int not in (89, 90):
            continue

        text = _extract_message_text(item)
        if not text:
            continue

        role = "user" if _is_incoming(item) else "assistant"
        out.append({"role": role, "text": text})

    return out[-limit:]

