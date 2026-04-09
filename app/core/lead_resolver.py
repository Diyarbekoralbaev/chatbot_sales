"""Resolve or auto-create the lead + contact for an incoming webhook.

Two paths:

1. **Webhook has a lead_id** — fetch the lead from amoCRM, derive the
   current pipeline and status.

2. **Webhook has no lead_id (unsorted case)** — search for an existing
   contact by sender_id; create one if not found; create a fresh lead
   tied to that contact in the default (UmarAI) pipeline with the
   pipeline's initial status.

Returns a `ResolvedLead` dataclass, or raises if the lead couldn't be
resolved or created.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import ResolvedLead, WebhookMessage
from app.core.status_router import initial_status_for, resolve_pipeline_id
from app.integrations.amocrm import oauth, rest

logger = logging.getLogger(__name__)


async def resolve_lead(
    *,
    session: AsyncSession,
    msg: WebhookMessage,
) -> ResolvedLead:
    """Resolve an existing lead or create a new one for an unsorted message."""
    access_token = await oauth.get_valid_access_token(session)

    if msg.lead_id:
        return await _resolve_existing(access_token=access_token, msg=msg)

    return await _create_for_unsorted(access_token=access_token, msg=msg)


async def _resolve_existing(*, access_token: str, msg: WebhookMessage) -> ResolvedLead:
    """Fetch an existing lead and pull pipeline/status from it."""
    assert msg.lead_id is not None

    lead_obj: dict[str, Any] = {}
    try:
        lead_obj = await rest.fetch_lead(access_token=access_token, lead_id=msg.lead_id)
    except httpx.HTTPError as e:
        logger.warning(
            "lead.fetch_failed falling_back_to_webhook_ids",
            extra={"lead_id": msg.lead_id, "error": str(e)[:200]},
        )

    pipeline_id = resolve_pipeline_id(
        msg.pipeline_id
        or (str(lead_obj.get("pipeline_id")) if lead_obj.get("pipeline_id") else None)
    )
    current_status_id = (
        str(lead_obj["status_id"]) if lead_obj.get("status_id") is not None else None
    )
    lead_name = str(lead_obj.get("name")) if lead_obj.get("name") else None

    logger.info(
        "lead.resolved",
        extra={
            "lead_id": msg.lead_id,
            "pipeline_id": pipeline_id,
            "status_id": current_status_id,
        },
    )
    return ResolvedLead(
        lead_id=msg.lead_id,
        contact_id=msg.contact_id,
        pipeline_id=pipeline_id,
        current_status_id=current_status_id,
        lead_name=lead_name,
    )


async def _create_for_unsorted(*, access_token: str, msg: WebhookMessage) -> ResolvedLead:
    """Auto-create contact + lead when webhook has no lead_id."""
    pipeline_id = resolve_pipeline_id(msg.pipeline_id)
    initial_status = initial_status_for(pipeline_id)

    # 1. Find or create contact
    contact_id = msg.contact_id
    if not contact_id and msg.sender_id:
        try:
            contact_id = await rest.search_contact_by_query(
                access_token=access_token, query=msg.sender_id
            )
        except httpx.HTTPError as e:
            logger.warning(
                "contact.search_failed",
                extra={"sender_id": msg.sender_id, "error": str(e)[:200]},
            )

    if not contact_id:
        contact_name = msg.sender_name or f"Unsorted {msg.sender_id or 'New'}"
        try:
            contact_id = await rest.create_contact(access_token=access_token, name=contact_name)
        except httpx.HTTPError as e:
            logger.error(
                "contact.create_failed",
                extra={"sender_id": msg.sender_id, "error": str(e)[:200]},
            )
            raise

    # 2. Create lead
    lead_name = f"New Lead from {msg.origin or 'chat'}"
    try:
        lead_id = await rest.create_lead(
            access_token=access_token,
            name=lead_name,
            pipeline_id=pipeline_id,
            status_id=initial_status,
            contact_id=contact_id,
        )
    except httpx.HTTPError as e:
        logger.error("lead.create_failed", extra={"error": str(e)[:200]})
        raise

    if lead_id is None:
        raise RuntimeError("Lead creation returned no id")

    logger.info(
        "lead.created",
        extra={
            "lead_id": lead_id,
            "contact_id": contact_id,
            "pipeline_id": pipeline_id,
            "status_id": initial_status,
        },
    )

    return ResolvedLead(
        lead_id=lead_id,
        contact_id=contact_id,
        pipeline_id=pipeline_id,
        current_status_id=initial_status,
        lead_name=lead_name,
    )
