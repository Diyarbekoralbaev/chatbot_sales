"""Pure functions for pipeline/status transitions.

No I/O, no side effects — just rules derived from `core.pipelines`.
These make the orchestrator in `message_processor.py` trivial to read.
"""

from __future__ import annotations

from app.core.models import AIReply
from app.core.pipelines import DEFAULT_PIPELINE_ID, get_behavior


def initial_status_for(pipeline_id: str | None) -> str:
    """Return the initial status_id for a freshly-created lead in the given pipeline."""
    return get_behavior(pipeline_id).initial_status_id


def resolve_pipeline_id(pipeline_id: str | None) -> str:
    """Normalize a possibly-missing pipeline_id, falling back to the default."""
    return pipeline_id or DEFAULT_PIPELINE_ID


def should_skip_buy_intent(pipeline_id: str | None, current_status_id: str | None) -> bool:
    """Return True if the lead is in a buy-intent status and the bot should stay silent.

    This is a hard rule for UmarAI: once a customer expresses intent to buy,
    manager takes over and the bot must not interject.
    """
    behavior = get_behavior(pipeline_id)
    if behavior.buy_intent_status_id is None:
        return False
    if not current_status_id:
        return False
    return str(current_status_id) == str(behavior.buy_intent_status_id)


def next_status_after_reply(pipeline_id: str | None, reply: AIReply) -> str | None:
    """Return the status_id the lead should move to after a successful bot reply.

    Priority:
    1. If the AI explicitly requested a status change, honor it (UmarAI JSON flow).
    2. Otherwise fall back to the pipeline's default `after_reply_status_id`.

    Returns `None` to leave the status unchanged.
    """
    if reply.change_to_status_id:
        return reply.change_to_status_id
    return get_behavior(pipeline_id).after_reply_status_id
