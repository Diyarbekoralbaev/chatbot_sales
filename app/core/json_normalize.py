"""LLM JSON normalization helpers.

Gemini often emits technically-invalid JSON:

- Escapes apostrophes as `\\'` inside strings (Uzbek `ma'qul` → `ma\\'qul`).
  This is a valid Python escape but NOT a valid JSON escape.
- Wraps the payload in ```json fences.
- Uses typo keys like `answser` / `change_to_status`.

These helpers fix the common cases before `json.loads` runs.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.models import AIReply

_FENCE_PREFIX = re.compile(r"^```[a-zA-Z0-9_-]*\s*")
_FENCE_SUFFIX = re.compile(r"\s*```$")


def normalize_llm_json(raw: str) -> str:
    """Best-effort cleanup of common LLM JSON emissions.

    - Strips ```json fences
    - Extracts first `{...}` block with balanced braces
    - Fixes the `\\'` escape bug
    """
    if not raw:
        return ""

    s = raw.strip()
    s = _FENCE_PREFIX.sub("", s)
    s = _FENCE_SUFFIX.sub("", s)

    # Find first balanced {...}
    start = s.find("{")
    if start < 0:
        return ""
    depth = 0
    end = -1
    for i in range(start, len(s)):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end < 0:
        return ""

    block = s[start:end]

    # Fix invalid-JSON `\'` — replace with plain `'`
    block = block.replace("\\'", "'")

    return block


def parse_umari_reply(raw: str) -> AIReply:
    """Parse a UmarAI LLM JSON response into an `AIReply`.

    Returns `AIReply(answer="", change_to_status_id=None, raw=raw)` on any
    parse failure — callers decide what to do with an empty answer.
    Normalizes typo keys: `answser` → `answer`, `change_to_status` →
    `change_to_status_id`.
    """
    block = normalize_llm_json(raw)
    if not block:
        return AIReply(answer="", change_to_status_id=None, raw=raw)

    try:
        obj: Any = json.loads(block)
    except (ValueError, json.JSONDecodeError):
        return AIReply(answer="", change_to_status_id=None, raw=raw)

    if not isinstance(obj, dict):
        return AIReply(answer="", change_to_status_id=None, raw=raw)

    if "answser" in obj and "answer" not in obj:
        obj["answer"] = obj["answser"]
    if "change_to_status" in obj and "change_to_status_id" not in obj:
        obj["change_to_status_id"] = obj["change_to_status"]

    answer = str(obj.get("answer") or "").strip()
    change = obj.get("change_to_status_id")
    change_str = str(change) if change not in (None, "") else None

    return AIReply(answer=answer, change_to_status_id=change_str, raw=raw)
