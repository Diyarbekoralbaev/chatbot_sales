"""amoCRM webhook receiver.

Thin routes only. Parses the incoming request, hands off to the
background processor so amoCRM gets its 200 OK fast (amoCRM aborts
webhooks that take longer than ~2 seconds).

Two route shapes exist because some chat connectors append the channel
scope_id to the webhook URL:

    POST /webhook
    POST /webhook/{scope_id}

Both behave identically — the `scope_id` path segment is ignored.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request

from app.core.message_processor import process_message
from app.core.webhook_parser import parse_webhook

logger = logging.getLogger(__name__)

router = APIRouter(tags=["webhook"])


async def _read_body(request: Request) -> dict[str, Any]:
    """Accept both form-encoded and JSON webhook bodies."""
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        data = await request.json()
        if not isinstance(data, dict):
            return {"payload": data}
        return data

    form_data = await request.form()
    return dict(form_data)


async def _handle(request: Request, background: BackgroundTasks) -> dict[str, str]:
    if request.method.upper() == "GET":
        return {"status": "ok"}

    try:
        raw = await _read_body(request)
    except Exception as e:
        logger.warning("webhook.body_parse_failed", extra={"error": str(e)[:200]})
        return {"status": "ok"}

    msg = parse_webhook(raw)
    if msg is None:
        logger.debug("webhook.ignored reason=not_message_add")
        return {"status": "ok"}

    background.add_task(process_message, msg)
    return {"status": "ok"}


@router.get("/webhook")
async def webhook_get(request: Request, background: BackgroundTasks) -> dict[str, str]:
    return await _handle(request, background)


@router.post("/webhook")
async def webhook_post(request: Request, background: BackgroundTasks) -> dict[str, str]:
    return await _handle(request, background)


@router.get("/webhook/{scope_id}")
async def webhook_scoped_get(
    scope_id: str, request: Request, background: BackgroundTasks
) -> dict[str, str]:
    return await _handle(request, background)


@router.post("/webhook/{scope_id}")
async def webhook_scoped_post(
    scope_id: str, request: Request, background: BackgroundTasks
) -> dict[str, str]:
    return await _handle(request, background)
