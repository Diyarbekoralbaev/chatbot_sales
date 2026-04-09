"""amoCRM API helper layer.

This module provides:
- Sending a message to a lead via Talks endpoint
- Fallback sending via Events endpoint
- Fetching message history via lead Events

All calls are async and use httpx.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import httpx

from app.config import AMOCRM_BASE_URL

logger = logging.getLogger(__name__)


def _headers(access_token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


async def send_message_via_talks(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    lead_id: str,
    text: str,
) -> bool:
    """Send message using Talks entity linked to lead.

    Tries:
    - POST /api/v4/leads/{lead_id}/talks

    Payload (minimal):
      {"message": {"text": "..."}}

    Returns True if accepted.
    """
    base = AMOCRM_BASE_URL.rstrip("/")
    url = f"{base}/api/v4/leads/{lead_id}/talks"
    payload = {"message": {"text": text}}

    r = await client.post(url, headers=_headers(access_token), json=payload)
    if r.status_code in (200, 201, 202, 204):
        logger.info("Sent message via talks. lead_id=%s", lead_id)
        return True

    logger.warning("Talks send failed. status=%s body=%s", r.status_code, r.text)
    return False


async def send_message_via_events(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    lead_id: str,
    contact_id: Optional[str],
    text: str,
) -> bool:
    """Send message by creating an event.

    POST /api/v4/events

    Returns True if accepted.
    """
    base = AMOCRM_BASE_URL.rstrip("/")
    url = f"{base}/api/v4/events"

    value_after: Dict[str, Any] = {"message": {"text": text}}
    if contact_id:
        value_after["message"]["receiver"] = {"client_id": str(contact_id)}

    payload = [
        {
            "entity_id": int(lead_id),
            "entity_type": "leads",
            "type": "message_delivered",
            "created_at": int(time.time()),
            "value_after": value_after,
        }
    ]

    r = await client.post(url, headers=_headers(access_token), json=payload)
    if r.status_code in (200, 201, 202, 204):
        logger.info("Sent message via events. lead_id=%s", lead_id)
        return True

    logger.warning("Events send failed. status=%s body=%s", r.status_code, r.text)
    return False


async def send_message_to_lead(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    lead_id: str,
    contact_id: Optional[str],
    text: str,
) -> bool:
    """High-level send with fallback."""

    try:
        ok = await send_message_via_talks(
            client=client,
            access_token=access_token,
            lead_id=lead_id,
            text=text,
        )
        if ok:
            return True
    except httpx.HTTPError:
        logger.exception("Talks send raised")

    try:
        ok = await send_message_via_events(
            client=client,
            access_token=access_token,
            lead_id=lead_id,
            contact_id=contact_id,
            text=text,
        )
        return ok
    except httpx.HTTPError:
        logger.exception("Events send raised")
        return False


async def fetch_message_events(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    lead_id: str,
    limit: int = 10,
) -> List[Dict[str, str]]:
    """Fetch message history from lead events.

    GET /api/v4/leads/{lead_id}/events?filter[type]=message_received,message_sent

    Returns chronological list: {role, text}
    """

    base = AMOCRM_BASE_URL.rstrip("/")
    url = f"{base}/api/v4/leads/{lead_id}/events"
    params = {
        "limit": max(1, min(limit, 50)),
        "filter[type]": "message_received,message_sent",
        "order": "desc",
    }

    r = await client.get(url, headers=_headers(access_token), params=params)
    if r.status_code == 204:
        return []
    r.raise_for_status()
    data = r.json() if r.content else {}

    embedded = data.get("_embedded") or {}
    events = embedded.get("events") or []

    out: List[Dict[str, str]] = []

    # reverse for chronological
    for e in reversed(events):
        va = e.get("value_after") or {}
        params = e.get("params") or {}

        text = None
        if isinstance(va, dict):
            msg = va.get("message")
            if isinstance(msg, dict):
                text = msg.get("text")
        if not text and isinstance(params, dict):
            msg = params.get("message")
            if isinstance(msg, dict):
                text = msg.get("text")
        if not text:
            text = e.get("text")
        if not text:
            continue

        etype = str(e.get("type") or "").lower()
        role = "user" if "received" in etype else "assistant"
        out.append({"role": role, "text": str(text)})

    return out

