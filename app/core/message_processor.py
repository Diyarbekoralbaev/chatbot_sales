"""Thin orchestrator for processing an incoming amoCRM message.

Reads like a recipe:

    parse-done (caller) → external filter → resolve lead →
    skip buy-intent check → generate AI reply → send chat reply →
    (only if sent) update lead status

Every branch is delegated to a purpose-built helper in `core/` or
`integrations/`. If you're adding new behavior, consider whether it
belongs in one of those helpers before touching this file.
"""

from __future__ import annotations

import logging

from app.core.lead_resolver import resolve_lead
from app.core.models import WebhookMessage
from app.core.reply_generator import generate_reply
from app.core.status_router import next_status_after_reply, should_skip_buy_intent
from app.core.webhook_parser import is_external_author
from app.db.session import async_session_maker
from app.integrations.amocrm import chat, oauth, rest

logger = logging.getLogger(__name__)


async def process_message(msg: WebhookMessage) -> None:
    """End-to-end pipeline for a parsed WebhookMessage."""
    logger.info(
        "webhook.received",
        extra={
            "lead_id": msg.lead_id,
            "chat_id": msg.chat_id,
            "origin": msg.origin,
            "author_type": msg.author_type,
        },
    )

    if not is_external_author(msg):
        logger.info("webhook.skipped reason=internal_author")
        return

    try:
        async with async_session_maker() as session:
            resolved = await resolve_lead(session=session, msg=msg)
    except Exception:
        logger.exception("processor.lead_resolve_failed")
        return

    if should_skip_buy_intent(resolved.pipeline_id, resolved.current_status_id):
        logger.info(
            "processor.skipped_buy_intent",
            extra={
                "lead_id": resolved.lead_id,
                "status_id": resolved.current_status_id,
            },
        )
        return

    try:
        async with async_session_maker() as session:
            access_token = await oauth.get_valid_access_token(session)
        reply = await generate_reply(
            access_token=access_token,
            resolved=resolved,
            msg=msg,
        )
    except Exception:
        logger.exception("processor.gemini_failed", extra={"lead_id": resolved.lead_id})
        return

    if not reply.answer:
        logger.info("processor.empty_answer skipping send", extra={"lead_id": resolved.lead_id})
        return

    sent = await chat.send_chat_message(
        chat_id=msg.chat_id,
        lead_id=int(resolved.lead_id),
        recipient_id=msg.sender_id,
        crm_dialog_id=int(msg.talk_id),
        crm_contact_id=int(resolved.contact_id) if resolved.contact_id else 0,
        crm_account_id=int(msg.account_id),
        text=reply.answer,
    )
    if not sent:
        logger.error("processor.send_failed", extra={"lead_id": resolved.lead_id})
        return

    next_status = next_status_after_reply(resolved.pipeline_id, reply)
    if not next_status:
        return

    try:
        async with async_session_maker() as session:
            access_token = await oauth.get_valid_access_token(session)
        await rest.update_lead_status(
            access_token=access_token,
            lead_id=resolved.lead_id,
            status_id=next_status,
        )
        logger.info(
            "lead.status_updated",
            extra={"lead_id": resolved.lead_id, "status_id": next_status},
        )
    except Exception:
        logger.exception(
            "processor.status_update_failed",
            extra={"lead_id": resolved.lead_id, "status_id": next_status},
        )
