"""Generate an AI reply for a resolved lead and incoming message.

The single entry point `generate_reply()` orchestrates:

1. Fetch chat history (both sources, pick the richer)
2. Build pipeline-specific prompt
3. Call Gemini (with retry)
4. Parse into `AIReply` (JSON for UmarAI, plain text for others)
"""

from __future__ import annotations

import logging

from app.core.json_normalize import parse_umari_reply
from app.core.models import AIReply, ResolvedLead, WebhookMessage
from app.core.pipelines import Pipeline
from app.core.prompt_builder import build_prompt
from app.integrations.amocrm.history import fetch_chat_history
from app.integrations.gemini.client import get_gemini_client

logger = logging.getLogger(__name__)


async def generate_reply(
    *,
    access_token: str,
    resolved: ResolvedLead,
    msg: WebhookMessage,
) -> AIReply:
    """Produce an `AIReply` for the given context. May raise on Gemini failure."""
    history = await fetch_chat_history(
        access_token=access_token,
        lead_id=resolved.lead_id,
        conversation_id=msg.chat_id,
    )

    prompt = await build_prompt(resolved=resolved, msg=msg, history=history)

    gemini = get_gemini_client()
    raw_text = await gemini.generate(
        system_text=prompt.system_text,
        user_text=prompt.user_text,
    )

    if resolved.pipeline_id == Pipeline.UMARI:
        reply = parse_umari_reply(raw_text)
        if not reply.answer:
            logger.error(
                "reply.umari.parse_failed",
                extra={"lead_id": resolved.lead_id, "raw": raw_text[:300]},
            )
        return reply

    # Non-UmarAI pipelines return plain text — no JSON parsing.
    return AIReply(answer=raw_text.strip(), change_to_status_id=None, raw=raw_text)
