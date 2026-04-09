"""Pipeline + status constants and behavior map.

All amoCRM pipeline IDs and their stage/status IDs are declared here.
To add a new pipeline: add its entry to `PIPELINE_BEHAVIORS`.

**IMPORTANT**: these IDs are account-specific. If you point this bot
at a different amoCRM account you MUST regenerate them. The legacy
repo had a `scripts/dump_pipelines_statuses.py` helper for this.
"""

from __future__ import annotations

from dataclasses import dataclass


# ─── Pipeline IDs ───────────────────────────────────────────────
class Pipeline:
    UMARI = "10567594"
    REKRUTING = "10537362"
    ANAMARKET = "10519586"


# ─── Status IDs per pipeline ────────────────────────────────────
STATUS_IDS: dict[str, dict[str, str]] = {
    Pipeline.UMARI: {
        "unsorted": "83355994",
        "new": "83355998",  # Yangi mijoz (AI)
        "info_given": "83496050",  # Ma'lumot berildi
        "buy_intent": "83356002",  # Sotib olmoqchi
    },
    Pipeline.REKRUTING: {
        "unsorted": "83138234",
        "new": "83138242",  # Yangi lid (ish)
    },
    Pipeline.ANAMARKET: {
        "unsorted": "83013718",
        "new": "83013722",  # Yangi lid
    },
}


@dataclass(frozen=True)
class PipelineBehavior:
    """How the bot should treat a given pipeline."""

    pipeline_id: str
    product: str
    initial_status_id: str  # status used for freshly-created leads
    after_reply_status_id: str  # default status after a successful bot reply
    buy_intent_status_id: str | None  # if lead is here, bot STOPS replying (None = no skip)


PIPELINE_BEHAVIORS: dict[str, PipelineBehavior] = {
    Pipeline.UMARI: PipelineBehavior(
        pipeline_id=Pipeline.UMARI,
        product="UmarAI",
        initial_status_id=STATUS_IDS[Pipeline.UMARI]["new"],
        after_reply_status_id=STATUS_IDS[Pipeline.UMARI]["new"],
        buy_intent_status_id=STATUS_IDS[Pipeline.UMARI]["buy_intent"],
    ),
    Pipeline.REKRUTING: PipelineBehavior(
        pipeline_id=Pipeline.REKRUTING,
        product="Rekruting",
        initial_status_id=STATUS_IDS[Pipeline.REKRUTING]["new"],
        after_reply_status_id=STATUS_IDS[Pipeline.REKRUTING]["new"],
        buy_intent_status_id=None,
    ),
    Pipeline.ANAMARKET: PipelineBehavior(
        pipeline_id=Pipeline.ANAMARKET,
        product="Anamarket",
        initial_status_id=STATUS_IDS[Pipeline.ANAMARKET]["new"],
        after_reply_status_id=STATUS_IDS[Pipeline.ANAMARKET]["new"],
        buy_intent_status_id=None,
    ),
}


DEFAULT_PIPELINE_ID = Pipeline.UMARI


def get_behavior(pipeline_id: str | None) -> PipelineBehavior:
    """Return behavior for a pipeline id, falling back to default."""
    if pipeline_id and pipeline_id in PIPELINE_BEHAVIORS:
        return PIPELINE_BEHAVIORS[pipeline_id]
    return PIPELINE_BEHAVIORS[DEFAULT_PIPELINE_ID]
