"""Build (system, user) prompt pair for a specific pipeline and lead stage.

This module owns the pipeline-specific prompt logic. Integrations stay
dumb: Gemini client just takes two strings; it doesn't know about
UmarAI stages or Anamarket product lookups.

The public entry point is `build_prompt()`. Internally it dispatches
to per-pipeline builders that share the shared history-compaction
helper.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from app.core.models import ResolvedLead, WebhookMessage
from app.core.pipelines import Pipeline
from app.integrations.amocrm.history import HistoryMessage
from app.integrations.anamarket.api import fetch_product_by_flow, product_json_to_markdown
from app.prompts.anamarket import SYSTEM_PROMPT as ANAMARKET_SYSTEM_PROMPT
from app.prompts.umari import (
    SYSTEM_PROMPT as UMARI_SYSTEM_PROMPT,
)
from app.prompts.umari import (
    build_umari_stage_system_prompt,
)

logger = logging.getLogger(__name__)

_CLOSER_INSTRUCTION = (
    "You are an AI sales agent. Do not just provide information. "
    "Always end with a call to action or a qualifying question. "
    "Your goal is to sell, not to support."
)


@dataclass(frozen=True)
class PromptPair:
    system_text: str
    user_text: str


# ────────────────────────────────────────────────────────────────────
# History compaction
# ────────────────────────────────────────────────────────────────────


def _history_to_markdown(
    history: list[HistoryMessage], *, max_messages: int = 12, max_chars: int = 4000
) -> str:
    """Turn message list into grep-friendly one-line-per-turn markdown."""
    lines: list[str] = []
    for m in history[-max_messages:]:
        role = str(m.get("role") or "")
        prefix = "U" if role == "user" else "A"
        text = " ".join(str(m.get("text") or "").split()).strip()
        if not text:
            continue
        lines.append(f"- {prefix}: {text}")
    md = "\n".join(lines)
    if len(md) > max_chars:
        md = md[-max_chars:]
        cut = md.find("- ")
        if cut > 0:
            md = md[cut:]
    return md or "- (empty)"


# ────────────────────────────────────────────────────────────────────
# Pipeline-specific builders
# ────────────────────────────────────────────────────────────────────


def _build_umari(*, resolved: ResolvedLead, msg: WebhookMessage, history_md: str) -> PromptPair:
    target_goal = "Конвертировать интерес в продажу подписки Umari AI."
    system_text = build_umari_stage_system_prompt(
        current_status_id=resolved.current_status_id,
        target_goal=target_goal,
        history_md=history_md,
    )
    user_text = f"### CURRENT CUSTOMER MESSAGE\n{msg.text.strip()}\n"
    return PromptPair(system_text=system_text, user_text=user_text)


async def _build_anamarket(
    *, resolved: ResolvedLead, msg: WebhookMessage, history_md: str
) -> PromptPair:
    target_goal = "Проконсультировать по товару и довести до подтверждения заказа/оплаты."

    # Inject product info if we can find a flow code in the lead name
    product_md = "(нет данных по товару — уточни у клиента, что именно он выбрал)"
    if resolved.lead_name:
        match = re.search(
            r"Buyurtma\s+raqami\s*:\s*([A-Za-z0-9_-]+)",
            resolved.lead_name,
            re.IGNORECASE,
        )
        if match:
            flow = match.group(1)
            try:
                data = await fetch_product_by_flow(flow=flow)
                product_md = product_json_to_markdown(data)
            except Exception as e:
                logger.warning(
                    "anamarket.product.fetch_failed",
                    extra={"flow": flow, "error": str(e)[:200]},
                )

    base_system = ANAMARKET_SYSTEM_PROMPT
    if "{product_info_from_api}" in base_system:
        base_system = base_system.replace("{product_info_from_api}", product_md)

    system_text = (
        f"{base_system.strip()}\n\n"
        f"### TARGET GOAL\n{target_goal}\n\n"
        f"### CHAT HISTORY\n{history_md}\n"
    )
    user_text = (
        f"### CURRENT CUSTOMER MESSAGE\n{msg.text.strip()}\n\n"
        "Ответь как ассистент (коротко и по делу), соблюдая правила из SYSTEM PROMPT."
    )
    return PromptPair(system_text=system_text, user_text=user_text)


def _build_rekruting(*, resolved: ResolvedLead, msg: WebhookMessage, history_md: str) -> PromptPair:
    # Legacy had no prompts/rekruting/, so we inline a minimal system text.
    # To customize, create app/prompts/rekruting/system.py and import it here.
    target_goal = "Collect candidate details and schedule an interview."
    system_text = (
        "You are a recruiting assistant. Be polite and structured. "
        f"{_CLOSER_INSTRUCTION}\n\n"
        "We help candidates apply for jobs. Collect key info: name, age, "
        "experience, desired role, and availability.\n\n"
        f"### TARGET GOAL\n{target_goal}\n\n"
        f"### CHAT HISTORY\n{history_md}\n"
    )
    user_text = f"### CURRENT CUSTOMER MESSAGE\n{msg.text.strip()}\n"
    return PromptPair(system_text=system_text, user_text=user_text)


def _build_generic(*, resolved: ResolvedLead, msg: WebhookMessage, history_md: str) -> PromptPair:
    system_text = (
        f"You are a sales assistant. {_CLOSER_INSTRUCTION}\n\n"
        "### TARGET GOAL\nQualify the lead and propose next step.\n\n"
        f"### CHAT HISTORY\n{history_md}\n"
    )
    user_text = f"### CURRENT CUSTOMER MESSAGE\n{msg.text.strip()}\n"
    return PromptPair(system_text=system_text, user_text=user_text)


# ────────────────────────────────────────────────────────────────────
# Public entry point
# ────────────────────────────────────────────────────────────────────


async def build_prompt(
    *,
    resolved: ResolvedLead,
    msg: WebhookMessage,
    history: list[HistoryMessage],
) -> PromptPair:
    """Build a system+user prompt pair for the given lead state and message."""
    history_md = _history_to_markdown(history)
    pipeline_id = resolved.pipeline_id

    if pipeline_id == Pipeline.UMARI:
        return _build_umari(resolved=resolved, msg=msg, history_md=history_md)
    if pipeline_id == Pipeline.ANAMARKET:
        return await _build_anamarket(resolved=resolved, msg=msg, history_md=history_md)
    if pipeline_id == Pipeline.REKRUTING:
        return _build_rekruting(resolved=resolved, msg=msg, history_md=history_md)
    return _build_generic(resolved=resolved, msg=msg, history_md=history_md)


# Re-export the UmarAI base prompt so tests/scripts can read it without
# reaching into app.prompts directly.
__all__ = ["UMARI_SYSTEM_PROMPT", "PromptPair", "build_prompt"]
