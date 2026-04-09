"""amoCRM REST v4 helpers.

Only the endpoints this bot actually needs:

- ``fetch_lead`` — read lead by id
- ``search_contact_by_query`` — find an existing contact by free-text query
- ``create_contact`` — create a minimal contact from name
- ``create_lead`` — create a lead tied to a contact, pipeline, and initial status
- ``update_lead_status`` — PATCH the lead's status_id

Every function expects an already-validated OAuth access token. Token
refresh lives in ``integrations/amocrm/oauth``.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.integrations.amocrm.client import rest_client, rest_headers

logger = logging.getLogger(__name__)


async def fetch_lead(*, access_token: str, lead_id: str) -> dict[str, Any]:
    """GET /api/v4/leads/{id}."""
    async with rest_client() as client:
        r = await client.get(f"/api/v4/leads/{lead_id}", headers=rest_headers(access_token))
        r.raise_for_status()
        return r.json()


async def search_contact_by_query(*, access_token: str, query: str) -> str | None:
    """GET /api/v4/contacts?query=... — returns first match id or None."""
    async with rest_client() as client:
        r = await client.get(
            "/api/v4/contacts",
            headers=rest_headers(access_token),
            params={"query": query},
        )
        if r.status_code == 204:
            return None
        r.raise_for_status()
        data = r.json() if r.content else {}

    contacts = (data.get("_embedded") or {}).get("contacts") or []
    if not contacts:
        return None
    cid = contacts[0].get("id")
    return str(cid) if cid is not None else None


async def create_contact(*, access_token: str, name: str) -> str | None:
    """POST /api/v4/contacts — returns new contact id."""
    async with rest_client() as client:
        r = await client.post(
            "/api/v4/contacts",
            headers=rest_headers(access_token),
            json=[{"name": name}],
        )
        r.raise_for_status()
        data = r.json() if r.content else {}

    contacts = (data.get("_embedded") or {}).get("contacts") or []
    if not contacts:
        return None
    cid = contacts[0].get("id")
    return str(cid) if cid is not None else None


async def create_lead(
    *,
    access_token: str,
    name: str,
    pipeline_id: str,
    status_id: str | None = None,
    contact_id: str | None = None,
) -> str | None:
    """POST /api/v4/leads — returns new lead id."""
    payload: dict[str, Any] = {
        "name": name,
        "pipeline_id": int(pipeline_id),
    }
    if status_id:
        payload["status_id"] = int(status_id)
    if contact_id:
        payload["_embedded"] = {"contacts": [{"id": int(contact_id)}]}

    async with rest_client() as client:
        r = await client.post(
            "/api/v4/leads",
            headers=rest_headers(access_token),
            json=[payload],
        )
        r.raise_for_status()
        data = r.json() if r.content else {}

    leads = (data.get("_embedded") or {}).get("leads") or []
    if not leads:
        return None
    lid = leads[0].get("id")
    return str(lid) if lid is not None else None


async def update_lead_status(*, access_token: str, lead_id: str, status_id: str) -> None:
    """PATCH /api/v4/leads/{id} — change status_id."""
    async with rest_client() as client:
        r = await client.patch(
            f"/api/v4/leads/{lead_id}",
            headers=rest_headers(access_token),
            json={"status_id": int(status_id)},
        )
        try:
            r.raise_for_status()
        except httpx.HTTPError:
            logger.error(
                "amocrm.rest.update_lead_status failed",
                extra={
                    "lead_id": lead_id,
                    "status_id": status_id,
                    "response_status": r.status_code,
                    "body": r.text[:300],
                },
            )
            raise
