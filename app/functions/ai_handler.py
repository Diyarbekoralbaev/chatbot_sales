"""AI response generation for amoCRM chats.

Contract
- Input: lead_id, pipeline_id, current_message
- Output: text reply to send back to amoCRM

Notes
- Fetches recent history from amoCRM lead notes (last N messages).
- Distinguishes user vs bot using note.created_by.

  IMPORTANT about IDs:
  - `created_by` is a *user_id* (amoCRM manager/user), NOT the account_id.
  - The number you see near "Супер админ" in the UI is often the *account id*
    (e.g., 32868766) and is NOT suitable for bot/user detection.

  Configure your bot/manager user IDs via env:
    AMOCRM_BOT_USER_IDS="13430342,123456"

- LLM: Google Gemini (Generative Language API) via HTTP.

Env vars (set in .env)
- GEMINI_API_KEY: required
- GEMINI_MODEL: optional (default: gemini-1.5-flash)
- AMOCRM_BOT_USER_IDS: optional (comma-separated ints)

This module is intentionally self-contained so it can be called from the webhook
background task.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
import json
from typing import Any, Dict, List, Optional

import httpx

try:
    from google import genai  # type: ignore
except Exception:  # pragma: no cover
    genai = None

from app.config import AMOCRM_BASE_URL
from app.prompts.anamarket import SYSTEM_PROMPT as ANAMARKET_SYSTEM_PROMPT
from app.prompts.umari import SYSTEM_PROMPT as UMARI_SYSTEM_PROMPT, build_umari_stage_system_prompt
from app.services.amo_timeline import fetch_lead_chat_history_from_timeline
from app.services.amojo_custom_origin import get_chat_history_via_custom_origin
from app.services.anamarket_api import fetch_product_by_flow, product_json_to_markdown

logger = logging.getLogger(__name__)


def _parse_int_list_env(name: str) -> List[int]:
    raw = os.getenv(name, "")
    if not raw.strip():
        return []
    out: List[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(int(part))
        except ValueError:
            logger.warning("Skipping invalid int in %s: %r", name, part)
    return out


DEFAULT_BOT_USER_IDS: List[int] = _parse_int_list_env("AMOCRM_BOT_USER_IDS")


@dataclass(frozen=True)
class ProductConfig:
    system_prompt: str
    knowledge_base: str
    target_goal: str


CLOSER_INSTRUCTION = (
    "You are an AI sales agent. Do not just provide information. "
    "Always end with a call to action or a qualifying question. "
    "Your goal is to sell, not to support."
)


# pipeline_id -> per-product AI behavior
PRODUCT_CONFIGS: Dict[str, ProductConfig] = {
    # UmarAI
    "10567594": ProductConfig(
        system_prompt=UMARI_SYSTEM_PROMPT,
        knowledge_base="",  # Included into UMARI_SYSTEM_PROMPT
        target_goal="Конвертировать интерес в продажу подписки Umari AI.",
    ),
    # Rekruting
    "10537362": ProductConfig(
        system_prompt=(
            "You are a recruiting assistant. Be polite and structured. " + CLOSER_INSTRUCTION
        ),
        knowledge_base=(
            "We help candidates apply for jobs. Collect key info: name, age, experience, desired role, "
            "and availability."
        ),
        target_goal="Collect candidate details and schedule an interview.",
    ),
    # Anamarket
    "10519586": ProductConfig(
        system_prompt=ANAMARKET_SYSTEM_PROMPT,
        knowledge_base="",  # Product info is injected into SYSTEM_PROMPT via {product_info_from_api}
        target_goal="Проконсультировать по товару и довести до подтверждения заказа/оплаты.",
    ),
}


def _amo_headers(access_token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}


def _extract_note_text(note: Dict[str, Any]) -> Optional[str]:
    """Best-effort extraction of human readable text from a lead note."""
    params = note.get("params")
    if isinstance(params, dict):
        for k in ("text", "message", "comment"):
            v = params.get(k)
            if v:
                return str(v)
    if note.get("text"):
        return str(note["text"])
    return None


async def get_chat_history(
    *,
    lead_id: str,
    access_token: str,
    limit: int = 10,
    bot_user_ids: Optional[List[int]] = None,
) -> List[Dict[str, str]]:
    """Fetch last messages for a lead.

    Uses lead notes endpoint as a universal source. For chats-based setups you might
    later switch to talks/chat API.

    Returns a list of messages: {"role": "user"|"assistant", "text": str}

    Notes:
    - amoCRM can return 204 No Content when there are no notes.
    """
    effective_bot_ids = (bot_user_ids if bot_user_ids is not None else DEFAULT_BOT_USER_IDS)

    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/leads/{lead_id}/notes"
    params = {"limit": max(1, min(limit, 50)), "order": "desc"}

    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(url, headers=_amo_headers(access_token), params=params)
        if r.status_code == 204:
            return []
        r.raise_for_status()
        data = r.json() if r.content else {}

    embedded = data.get("_embedded") or {}
    notes = embedded.get("notes") or []

    out: List[Dict[str, str]] = []

    for n in reversed(notes):
        text = _extract_note_text(n)
        if not text:
            continue

        created_by = n.get("created_by")
        is_bot = False
        if created_by is not None:
            try:
                is_bot = int(created_by) in effective_bot_ids
            except (TypeError, ValueError):
                is_bot = False

        out.append({"role": "assistant" if is_bot else "user", "text": text})

    return out


async def get_chat_history_from_chat_id(
    *,
    chat_id: str,
    access_token: str,
    limit: int = 10,
) -> List[Dict[str, str]]:
    """Fetch last messages for a chat via amoCRM Chats API.

    Expected endpoint (per your guidance):
      GET /api/v4/chats/messages?chat_id={chat_id}

    Returns list of {role, text}.
    """
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/chats/messages"
    params = {"chat_id": chat_id, "limit": max(1, min(limit, 50))}

    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(url, headers=_amo_headers(access_token), params=params)
        if r.status_code == 204:
            return []
        r.raise_for_status()
        data = r.json() if r.content else {}

    embedded = data.get("_embedded") or {}
    messages = embedded.get("messages") or data.get("messages") or []

    out: List[Dict[str, str]] = []
    for m in messages:
        text = None
        if isinstance(m.get("message"), dict):
            text = m["message"].get("text")
        if not text:
            text = m.get("text")
        if not text:
            continue

        # Role heuristics: incoming/external -> user, outgoing/user -> assistant
        direction = str(m.get("type") or m.get("direction") or "").lower()
        author_type = str((m.get("author") or {}).get("type") or m.get("author_type") or "").lower()

        is_user = direction in {"incoming", "in"} or author_type in {"external", "contact", "client", "customer"}
        out.append({"role": "user" if is_user else "assistant", "text": str(text)})

    return out


def _gemini_client(api_key: str):
    if genai is None:
        raise RuntimeError(
            "google-genai SDK is not installed. Install it with: pip install google-genai"
        )
    # Type hint for linters/IDE: at this point genai is the imported module.
    genai_mod = genai  # type: ignore[assignment]
    return genai_mod.Client(api_key=api_key)


async def _gemini_generate(
    *,
    api_key: str,
    model: str,
    system_text: str,
    user_text: str,
) -> str:
    """Generate using Google Gemini.

    Prefers official google-genai SDK if installed; otherwise falls back to
    REST API via httpx.
    """

    prompt = system_text + "\n\n" + user_text

    # SDK path with retry on transient errors (503 UNAVAILABLE, 429, etc.)
    if genai is not None:
        def _call() -> str:
            client = _gemini_client(api_key)
            resp = client.models.generate_content(model=model, contents=prompt)
            return (resp.text or "").strip()

        last_exc: Optional[Exception] = None
        for attempt in range(1, 5):  # 4 attempts total
            try:
                text = await asyncio.to_thread(_call)
                if not text:
                    raise RuntimeError("Gemini returned empty response")
                return text
            except Exception as e:
                last_exc = e
                msg = str(e)
                # Retry on transient server errors; fail fast on auth/validation
                is_transient = any(
                    s in msg for s in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "overloaded", "high demand")
                )
                if not is_transient or attempt == 4:
                    raise
                delay = 2 ** attempt  # 2s, 4s, 8s
                logger.warning(
                    "Gemini transient error (attempt %d/4): %s — retrying in %ds",
                    attempt, msg[:200], delay,
                )
                await asyncio.sleep(delay)
        # Unreachable, but keep mypy happy
        if last_exc:
            raise last_exc
        raise RuntimeError("Gemini retry loop exited unexpectedly")

    # REST fallback path
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"Content-Type": "application/json"}
    params = {"key": api_key}

    payload: Dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 512},
    }

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(url, headers=headers, params=params, json=payload)
        r.raise_for_status()
        data = r.json()

    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        logger.error("Unexpected Gemini response shape: %s", data)
        raise RuntimeError("Failed to parse Gemini response") from e

    if not text:
        raise RuntimeError("Gemini returned empty response")
    return text


def _history_to_markdown(history: List[Dict[str, str]], *, max_messages: int = 12, max_chars: int = 4000) -> str:
    """Compact markdown history to reduce tokens.

    Output example:
      - U: привет
      - A: здравствуйте!

    Truncates by message count and then by total char budget.
    """

    lines: List[str] = []
    for m in history[-max_messages:]:
        role = str(m.get("role") or "")
        prefix = "U" if role == "user" else "A"
        text = str(m.get("text") or "").strip()
        if not text:
            continue
        # one-line-ish
        text = " ".join(text.split())
        lines.append(f"- {prefix}: {text}")

    md = "\n".join(lines)
    if len(md) > max_chars:
        md = md[-max_chars:]
        # keep clean start
        cut = md.find("- ")
        if cut > 0:
            md = md[cut:]
    return md


async def generate_ai_reply(
    *,
    lead_id: str,
    pipeline_id: str,
    current_message: str,
    access_token: str,
    gemini_api_key: str,
    gemini_model: str = "gemini-2.5-flash",
    bot_user_ids: Optional[List[int]] = None,
    chat_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    lead_name: Optional[str] = None,
    lead_status_id: Optional[str] = None,
) -> str:
    """Generate AI reply text for a given lead/pipeline."""
    cfg = PRODUCT_CONFIGS.get(str(pipeline_id))
    if cfg is None:
        cfg = ProductConfig(
            system_prompt="You are a sales assistant. " + CLOSER_INSTRUCTION,
            knowledge_base="",
            target_goal="Qualify the lead and propose next step.",
        )

    # Dynamic context for Anamarket product (must happen before prompt assembly)
    if str(pipeline_id) == "10519586":
        product_md = ""
        flow = None
        if lead_name:
            m = re.search(r"Buyurtma\s+raqami\s*:\s*([A-Za-z0-9_-]+)", lead_name, re.IGNORECASE)
            if m:
                flow = m.group(1)

        if flow:
            try:
                product_json = await fetch_product_by_flow(flow=flow)
                product_md = product_json_to_markdown(product_json)
            except Exception:
                logger.exception("Failed to fetch Anamarket product by flow=%s", flow)
                product_md = ""

        if "{product_info_from_api}" in cfg.system_prompt:
            cfg = ProductConfig(
                system_prompt=cfg.system_prompt.replace(
                    "{product_info_from_api}",
                    product_md or "(нет данных по товару — уточни у клиента, что именно он выбрал)",
                ),
                knowledge_base=cfg.knowledge_base,
                target_goal=cfg.target_goal,
            )

    history: List[Dict[str, str]] = []

    # 1) Preferred (no amojo secret required): amoCRM UI timeline endpoint.
    # It contains chat messages as items of type 89/90.
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            history = await fetch_lead_chat_history_from_timeline(
                client=client,
                access_token=access_token,
                lead_id=str(lead_id),
                limit=20,
            )
    except Exception:
        logger.exception("Failed to fetch chat history via UI timeline. lead_id=%s", lead_id)
        history = []

    # 2) Optional: amojo v2 custom origin history (requires secret; usually provider-side)
    if not history and conversation_id and os.getenv("AMOJO_V2_SCOPE_ID") and os.getenv("AMOJO_V2_SECRET"):
        try:
            data = await get_chat_history_via_custom_origin(conversation_id=str(conversation_id), limit=20)

            items = None
            for key in ("history", "messages", "_embedded"):
                if key in data:
                    items = data.get(key)
                    break
            if isinstance(items, dict):
                items = items.get("messages") or items.get("history")

            if isinstance(items, list):
                for m in items[-20:]:
                    if not isinstance(m, dict):
                        continue
                    msg = m.get("message") if isinstance(m.get("message"), dict) else m
                    text = None
                    if isinstance(msg, dict):
                        text = msg.get("text") or msg.get("message") or msg.get("body")
                    if not text:
                        continue

                    direction = str(m.get("type") or m.get("direction") or "").lower()
                    from_obj = m.get("sender") or m.get("author") or {}
                    from_type = str((from_obj or {}).get("type") or "").lower()
                    is_user = direction in {"incoming", "in"} or from_type in {"external", "contact", "client", "customer"}
                    history.append({"role": "user" if is_user else "assistant", "text": str(text)})
        except Exception:
            logger.exception("Failed to fetch/parse custom origin history. conversation_id=%s", conversation_id)
            history = []

    # 3) Last resort: lead notes
    if not history:
        history = await get_chat_history(
            lead_id=str(lead_id),
            access_token=access_token,
            limit=10,
            bot_user_ids=bot_user_ids,
        )

    # Build compact prompt (markdown)
    history_md = _history_to_markdown(history, max_messages=12)

    # UmarAI stage-aware behavior: ask model to return strict JSON we can parse.
    # For other products we keep returning plain text.
    is_umari = str(pipeline_id) == "10567594"

    if is_umari:
        system_text = build_umari_stage_system_prompt(
            current_status_id=lead_status_id,
            target_goal=cfg.target_goal,
            history_md=history_md,
        )

        user_text = (
            "### CURRENT CUSTOMER MESSAGE\n"
            f"{current_message.strip()}\n"
        )
    else:
        system_text = (
            f"{cfg.system_prompt.strip()}\n\n"
            f"### TARGET GOAL\n{cfg.target_goal}\n\n"
            f"### CHAT HISTORY\n"
            f"{history_md if history_md else '- (empty)'}\n"
        )

        user_text = (
            "### CURRENT CUSTOMER MESSAGE\n"
            f"{current_message.strip()}\n\n"
            "Ответь как ассистент (коротко и по делу), соблюдая правила из SYSTEM PROMPT."
        )

    reply = await _gemini_generate(
        api_key=gemini_api_key,
        model=gemini_model,
        system_text=system_text,
        user_text=user_text,
    )

    return reply


def extract_first_json_object(text: str) -> Optional[str]:
    """Extract the first JSON object substring from model output.

    Gemini sometimes wraps JSON with text or code fences. We defensively
    locate the first '{' ... matching '}' block.
    """
    if not text:
        return None

    s = text.strip()
    # Strip code fences if present
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*", "", s).strip()
        if s.endswith("```"):
            s = s[:-3].strip()

    start = s.find("{")
    if start < 0:
        return None

    depth = 0
    for i in range(start, len(s)):
        ch = s[i]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return s[start:i+1]
    return None


def parse_umari_llm_json(text: str) -> Optional[Dict[str, Any]]:
    """Parse UmarAI LLM JSON output into a dict.

    Returns None if parsing fails.
    Normalizes keys: answer, change_to_status_id.
    """
    raw = extract_first_json_object(text)
    if not raw:
        return None
    try:
        obj = json.loads(raw)
    except Exception:
        return None

    if not isinstance(obj, dict):
        return None

    # Normalize common typos
    if "answser" in obj and "answer" not in obj:
        obj["answer"] = obj.get("answser")

    if "change_to_status" in obj and "change_to_status_id" not in obj:
        obj["change_to_status_id"] = obj.get("change_to_status")

    answer = obj.get("answer")
    if answer is None:
        answer = ""

    change = obj.get("change_to_status_id")
    if change is None or change == "":
        change = None

    return {
        "answer": str(answer),
        "change_to_status_id": str(change) if change is not None else None,
    }
