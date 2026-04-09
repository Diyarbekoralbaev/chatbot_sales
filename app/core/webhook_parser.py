"""Parse amoCRM webhook payloads into `WebhookMessage`.

amoCRM sends webhooks as form-encoded data with nested brackets like
`message[add][0][text]`. We handle that shape plus a JSON fallback.

`parse_webhook()` returns `None` for non-message events (e.g. `talk[update]`)
so the webhook route can quickly ignore them.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from app.core.models import WebhookMessage

_EXTERNAL_AUTHOR_TYPES = frozenset({"external", "contact", "client", "customer"})


def _extract_from_suffix(raw: dict[str, Any], *, key_prefix: str, suffix: str) -> str | None:
    for k, v in raw.items():
        ks = str(k)
        if ks.startswith(key_prefix) and ks.endswith(suffix) and v not in (None, ""):
            return str(v)
    return None


def _extract_any(raw: dict[str, Any], keys: Iterable[str]) -> str | None:
    for k in keys:
        v = raw.get(k)
        if v not in (None, ""):
            return str(v)
    return None


def _has_prefix(raw: dict[str, Any], prefix: str) -> bool:
    return any(str(k).startswith(prefix) for k in raw)


def parse_webhook(raw: dict[str, Any]) -> WebhookMessage | None:
    """Convert a raw webhook dict into a `WebhookMessage`.

    Returns `None` if this isn't a message-add event or if required
    fields are missing.
    """
    if not _has_prefix(raw, "message[add]"):
        return None

    prefix = "message[add]"

    message_id = _extract_from_suffix(raw, key_prefix=prefix, suffix="[id]") or ""
    text = _extract_from_suffix(raw, key_prefix=prefix, suffix="[text]") or ""
    chat_id = _extract_any(raw, [f"{prefix}[0][chat_id]"]) or ""
    talk_id = _extract_any(raw, [f"{prefix}[0][talk_id]"]) or ""
    origin = _extract_any(raw, [f"{prefix}[0][origin]"]) or ""

    lead_id = _extract_any(
        raw,
        [
            f"{prefix}[0][entity_id]",
            f"{prefix}[0][element_id]",
            f"{prefix}[0][lead_id]",
        ],
    )
    pipeline_id = _extract_any(
        raw,
        [
            f"{prefix}[0][pipeline_id]",
            "leads[update][0][pipeline_id]",
        ],
    )
    contact_id = _extract_any(
        raw,
        [
            f"{prefix}[0][contact_id]",
            f"{prefix}[0][author][contact_id]",
            f"{prefix}[0][contact][id]",
        ],
    )
    sender_id = (
        _extract_any(
            raw,
            [
                f"{prefix}[0][sender_id]",
                f"{prefix}[0][author_id]",
                f"{prefix}[0][author][id]",
                f"{prefix}[0][author][uuid]",
                "payload[sender][id]",
            ],
        )
        or ""
    )
    sender_name = _extract_any(raw, [f"{prefix}[0][author][name]"]) or "Client"
    author_type = (
        _extract_any(
            raw,
            [
                f"{prefix}[0][author_type]",
                f"{prefix}[0][author][type]",
                f"{prefix}[0][author][role]",
            ],
        )
        or ""
    )
    account_id = _extract_any(raw, ["account[id]"]) or ""

    if not message_id or not chat_id or not sender_id or not account_id:
        return None

    return WebhookMessage(
        message_id=message_id,
        text=text,
        chat_id=chat_id,
        talk_id=talk_id,
        lead_id=lead_id,
        pipeline_id=pipeline_id,
        contact_id=contact_id,
        sender_id=sender_id,
        sender_name=sender_name,
        author_type=author_type,
        origin=origin,
        account_id=account_id,
    )


def is_external_author(msg: WebhookMessage) -> bool:
    """Return True iff the author is an end customer (not a manager/bot)."""
    return msg.author_type.lower() in _EXTERNAL_AUTHOR_TYPES
