"""Immutable dataclasses used throughout the core layer.

These are the ONLY shape-carrying types passed between core modules.
They're ``frozen=True`` so downstream code can't mutate them by accident.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WebhookMessage:
    """Parsed incoming message event from amoCRM webhook."""

    message_id: str
    text: str
    chat_id: str
    talk_id: str
    lead_id: str | None
    pipeline_id: str | None
    contact_id: str | None
    sender_id: str
    sender_name: str
    author_type: str
    origin: str
    account_id: str  # amoCRM account id from `account[id]`


@dataclass(frozen=True)
class ResolvedLead:
    """Lead + contact + pipeline resolved from a `WebhookMessage`.

    Either fetched from amoCRM (lead already existed) or freshly created
    (unsorted auto-creation flow).
    """

    lead_id: str
    contact_id: str | None
    pipeline_id: str
    current_status_id: str | None
    lead_name: str | None


@dataclass(frozen=True)
class AIReply:
    """Gemini reply normalized into the shape the processor consumes.

    ``answer`` is always present (empty string if the LLM returned nothing
    usable). ``change_to_status_id`` is only populated for UmarAI pipeline
    responses that explicitly requested a status transition.
    """

    answer: str
    change_to_status_id: str | None
    raw: str  # original LLM output for debugging
