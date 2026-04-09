"""UmarAI stage-aware prompt builder.

We keep the base SYSTEM_PROMPT in system.py and add a builder that extends it
with:
- allowed pipeline stage IDs
- current lead status_id
- strict JSON output formatting rules

This keeps ai_handler.py orchestration clean.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .system import SYSTEM_PROMPT


@dataclass(frozen=True)
class UmarAIStageIds:
    new: str = "83355998"            # Yangi mijOz (AI)
    info_given: str = "83496050"     # Ma'lumot berildi
    buy_intent: str = "83356002"     # Sotib olmoqchi


def build_umari_stage_system_prompt(
    *,
    current_status_id: Optional[str],
    target_goal: str,
    history_md: str,
    stage_ids: UmarAIStageIds = UmarAIStageIds(),
) -> str:
    current_status = str(current_status_id) if current_status_id is not None else "unknown"
    history_block = history_md if history_md else "- (empty)"

    return (
        f"{SYSTEM_PROMPT.strip()}\n\n"
        "### PIPELINE STAGES (UmarAI)\n"
        "You MUST use ONLY these status IDs if you decide to change the lead status:\n"
        f"- {stage_ids.new}: NEW (Yangi mijOz)\n"
        f"- {stage_ids.info_given}: INFO_GIVEN (Ma'lumot berildi)\n"
        f"- {stage_ids.buy_intent}: BUY_INTENT (Sotib olmoqchi)\n\n"
        "### CURRENT LEAD STAGE\n"
        f"current_status_id: {current_status}\n\n"
        "### OUTPUT FORMAT (STRICT)\n"
        "Return ONLY valid JSON. No markdown. No extra text.\n"
        "Schema:\n"
        "{\n"
        "  \"answer\": string,\n"
        "  \"change_to_status_id\": string|null\n"
        "}\n\n"
        "Rules for change_to_status_id:\n"
        f"- If current_status_id == {stage_ids.new}: after you answer, set change_to_status_id to {stage_ids.info_given}.\n"
        f"- If current_status_id == {stage_ids.info_given}: keep selling. If customer clearly expresses intent to buy (in RU or UZ), set change_to_status_id to {stage_ids.buy_intent}.\n"
        f"- If current_status_id == {stage_ids.buy_intent}: set change_to_status_id to null, and answer should be short (or can be an empty string) because humans will take over.\n"
        "- If current_status_id is unknown: behave like NEW and set change_to_status_id to INFO_GIVEN.\n\n"
        f"### TARGET GOAL\n{target_goal}\n\n"
        "### CHAT HISTORY\n"
        f"{history_block}\n"
    )

