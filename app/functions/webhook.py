import logging
import os
import time
import asyncio
from typing import Any, Dict, Iterable, List, Optional, Tuple

from dataclasses import dataclass, field
import httpx
from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.exceptions import HTTPException

from app.config import AMOCRM_BASE_URL
from app.db.db import async_session_maker
from app.functions.ai_handler import generate_ai_reply, parse_umari_llm_json
from app.functions.amocrm_oauth import get_valid_access_token
from app.services.amo_api import send_message_to_lead
from app.services.amo_chat import send_amojo_message
from app.services.amojo_custom_origin import send_bot_text_via_custom_origin
from app.services.amojo_v2_send import send_message_reply

router = APIRouter()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# --- Pipeline config (IDs provided by you)
PIPELINE_IDS: Dict[str, str] = {
    "UmarAI": "10567594",
    "Rekruting": "10537362",
    "Anamarket": "10519586",
}

# Status (stage) IDs per pipeline (from scripts/dump_pipelines_statuses.py output)
STATUS_IDS: Dict[str, Dict[str, str]] = {
    PIPELINE_IDS["Anamarket"]: {
        "unsorted": "83013718",
        "new": "83013722",  # Yangi lid
    },
    PIPELINE_IDS["Rekruting"]: {
        "unsorted": "83138234",
        "new": "83138242",  # Yangi lid (ish)
    },
    PIPELINE_IDS["UmarAI"]: {
        "unsorted": "83355994",
        "new": "83355998",  # Yangi mijOz (AI)
        "ma_lumot_berildi": "83496050",
        "sotib_olmoqchi": "83356002",
    },
}


# Pipeline_id -> behavior
PIPELINES: Dict[str, Dict[str, str]] = {
    PIPELINE_IDS["UmarAI"]: {
        "product": "UmarAI",
        "after_reply_status_id": STATUS_IDS[PIPELINE_IDS["UmarAI"]]["new"],
    },
    PIPELINE_IDS["Rekruting"]: {
        "product": "Rekruting",
        "after_reply_status_id": STATUS_IDS[PIPELINE_IDS["Rekruting"]]["new"],
    },
    PIPELINE_IDS["Anamarket"]: {
        "product": "Anamarket",
        "after_reply_status_id": STATUS_IDS[PIPELINE_IDS["Anamarket"]]["new"],
    },
}


def _amo_headers(access_token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _event_present(raw_data: Dict[str, Any], prefix: str) -> bool:
    return any(str(k).startswith(prefix) for k in raw_data.keys())


def _extract_from_suffix(
    raw_data: Dict[str, Any], *, key_prefix: str, suffix: str
) -> Optional[str]:
    for k, v in raw_data.items():
        ks = str(k)
        if ks.startswith(key_prefix) and ks.endswith(suffix) and v not in (None, ""):
            return str(v)
    return None


def _extract_any(raw_data: Dict[str, Any], keys: Iterable[str]) -> Optional[str]:
    for k in keys:
        v = raw_data.get(k)
        if v not in (None, ""):
            return str(v)
    return None


def _dedup_key(raw_data: Dict[str, Any]) -> Optional[str]:
    return (
        _extract_from_suffix(raw_data, key_prefix="message[add]", suffix="[id]")
        or _extract_from_suffix(raw_data, key_prefix="message[add]", suffix="[msgid]")
        or _extract_any(raw_data, ["payload[msgid]", "payload[0][msgid]", "msgid"])
    )


def _parse_message_add(raw_data: Dict[str, Any]) -> Dict[str, Optional[str]]:
    prefix = "message[add]"

    message_id = _extract_from_suffix(raw_data, key_prefix=prefix, suffix="[id]")
    message_text = _extract_from_suffix(raw_data, key_prefix=prefix, suffix="[text]")

    chat_id = _extract_any(raw_data, [f"{prefix}[0][chat_id]"])
    talk_id = _extract_any(raw_data, [f"{prefix}[0][talk_id]"])
    origin = _extract_any(raw_data, [f"{prefix}[0][origin]"])

    conversation_id = _extract_any(
        raw_data,
        [
            f"{prefix}[0][conversation_id]",
            "payload[conversation_id]",
            "payload[0][conversation_id]",
            "conversation_id",
        ],
    )
    msgid = _extract_any(
        raw_data,
        [
            f"{prefix}[0][msgid]",
            "payload[msgid]",
            "payload[0][msgid]",
            "msgid",
        ],
    )

    lead_id = _extract_any(
        raw_data,
        [
            f"{prefix}[0][entity_id]",
            f"{prefix}[0][element_id]",
            f"{prefix}[0][lead_id]",
        ],
    )

    pipeline_id = _extract_any(
        raw_data,
        [
            f"{prefix}[0][pipeline_id]",
            "leads[update][0][pipeline_id]",
        ],
    )

    sender_id = _extract_any(
        raw_data,
        [
            f"{prefix}[0][sender_id]",
            f"{prefix}[0][author_id]",
            f"{prefix}[0][author][id]",
            f"{prefix}[0][author][uuid]",
            "payload[sender][id]",
            "payload[0][sender][id]",
        ],
    )

    recipient_id = _extract_any(
        raw_data,
        [
            f"{prefix}[0][recipient_id]",
            f"{prefix}[0][author][id]",
            "payload[receiver][id]",
            "payload[0][receiver][id]",
        ],
    )

    author_type = _extract_any(
        raw_data,
        [
            f"{prefix}[0][author_type]",
            f"{prefix}[0][author][type]",
            f"{prefix}[0][author][role]",
        ],
    )

    contact_id = _extract_any(
        raw_data,
        [
            f"{prefix}[0][contact_id]",
            f"{prefix}[0][author][contact_id]",
            f"{prefix}[0][contact][id]",
        ],
    )

    return {
        "event": "message_add",
        "message_id": message_id,
        "msgid": msgid,
        "conversation_id": conversation_id,
        "lead_id": lead_id,
        "pipeline_id": pipeline_id,
        "message_text": message_text,
        "sender_id": sender_id,
        "author_type": author_type,
        "contact_id": contact_id,
        "chat_id": chat_id,
        "talk_id": talk_id,
        "origin": origin,
        "recipient_id": recipient_id,
    }


def _is_external_author(author_type: Optional[str]) -> bool:
    if not author_type:
        return False
    t = str(author_type).strip().lower()
    return t in {"external", "contact", "client", "customer"}


def _initial_status_id_for_pipeline(pipeline_id: str) -> Optional[str]:
    cfg = STATUS_IDS.get(str(pipeline_id))
    if not cfg:
        return None
    return cfg.get("new")


def _select_pipeline(pipeline_id: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    if not pipeline_id:
        return None, None
    cfg = PIPELINES.get(str(pipeline_id))
    if not cfg:
        return str(pipeline_id), None
    return str(pipeline_id), cfg.get("after_reply_status_id")


# --- Simple in-memory dedup
_DEDUP_TTL_SECONDS = 60 * 30
_seen_message_ids: Dict[str, float] = {}
_seen_lock = asyncio.Lock()


async def _dedup_check_and_mark(message_id: Optional[str]) -> bool:
    if not message_id:
        return True

    now = time.time()
    async with _seen_lock:
        expired = [mid for mid, ts in _seen_message_ids.items() if now - ts > _DEDUP_TTL_SECONDS]
        for mid in expired:
            _seen_message_ids.pop(mid, None)

        if message_id in _seen_message_ids:
            return False

        _seen_message_ids[message_id] = now
        return True


async def _fetch_lead_details(
    *, client: httpx.AsyncClient, access_token: str, lead_id: str
) -> Dict[str, Any]:
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/leads/{lead_id}"
    r = await client.get(url, headers=_amo_headers(access_token))
    r.raise_for_status()
    return r.json()


async def _search_contact_by_query(
    *, client: httpx.AsyncClient, access_token: str, query: str
) -> Optional[str]:
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/contacts"
    r = await client.get(url, headers=_amo_headers(access_token), params={"query": query})
    r.raise_for_status()
    data = r.json() if r.content else {}

    embedded = data.get("_embedded") or {}
    contacts = embedded.get("contacts") or []
    if not contacts:
        return None

    cid = contacts[0].get("id")
    return str(cid) if cid is not None else None


async def _create_contact(
    *, client: httpx.AsyncClient, access_token: str, name: str
) -> Optional[str]:
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/contacts"
    r = await client.post(url, headers=_amo_headers(access_token), json=[{"name": name}])
    r.raise_for_status()
    data = r.json() if r.content else {}

    embedded = data.get("_embedded") or {}
    contacts = embedded.get("contacts") or []
    if not contacts:
        return None

    cid = contacts[0].get("id")
    return str(cid) if cid is not None else None


async def _create_lead(
    *,
    client: httpx.AsyncClient,
    access_token: str,
    name: str,
    pipeline_id: str,
    status_id: Optional[str],
    contact_id: Optional[str],
) -> Optional[str]:
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/leads"

    lead: Dict[str, Any] = {
        "name": name,
        "pipeline_id": int(pipeline_id),
    }
    if status_id:
        lead["status_id"] = int(status_id)
    if contact_id:
        lead["_embedded"] = {"contacts": [{"id": int(contact_id)}]}

    r = await client.post(url, headers=_amo_headers(access_token), json=[lead])
    r.raise_for_status()
    data = r.json() if r.content else {}

    embedded = data.get("_embedded") or {}
    leads = embedded.get("leads") or []
    if not leads:
        return None

    lid = leads[0].get("id")
    return str(lid) if lid is not None else None


async def update_lead_status(
    *, client: httpx.AsyncClient, access_token: str, lead_id: str, status_id: str
) -> None:
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/leads/{lead_id}"
    r = await client.patch(url, headers=_amo_headers(access_token), json={"status_id": int(status_id)})
    r.raise_for_status()


# --- Debounce settings (combine multiple quick user messages into one)
_DEBOUNCE_SECONDS = float(os.getenv("AMO_BOT_DEBOUNCE_SECONDS", "8"))


@dataclass
class _DebounceEntry:
    last_ts: float
    messages: List[str] = field(default_factory=list)
    task: Optional[asyncio.Task] = None
    last_raw_data: Optional[Dict[str, Any]] = None


_debounce: Dict[str, _DebounceEntry] = {}
_debounce_lock = asyncio.Lock()


def _debounce_key(parsed: Dict[str, Optional[str]]) -> str:
    """Key for grouping messages.

    Prefer chat_id (best), then conversation_id, then lead_id.
    Include sender_id to avoid cross-user mixing.
    Include origin to keep channels isolated.
    """
    origin = parsed.get("origin") or ""
    sender = parsed.get("sender_id") or ""
    chat = parsed.get("chat_id") or ""
    convo = parsed.get("conversation_id") or ""
    lead = parsed.get("lead_id") or ""

    base = chat or convo or lead or "unknown"
    return f"{origin}:{base}:{sender}"


async def _debounce_flush_later(key: str) -> None:
    """Sleep until the debounce window is quiet, then flush once."""
    while True:
        await asyncio.sleep(_DEBOUNCE_SECONDS)
        async with _debounce_lock:
            entry = _debounce.get(key)
            if not entry:
                return
            quiet_for = time.time() - entry.last_ts
            if quiet_for < _DEBOUNCE_SECONDS:
                # New message arrived during wait; keep sleeping.
                continue

            combined = "\n".join([m for m in entry.messages if m.strip()]).strip()
            raw_data_to_use = entry.last_raw_data
            _debounce.pop(key, None)
            break

    if not combined:
        return

    if raw_data_to_use is None:
        logger.error("Debounce flush has no raw_data (key=%s); skipping", key)
        return

    await _process_amo_message_impl(raw_data_to_use, combined_text_override=combined)


async def _queue_debounced_message(*, key: str, text: str, raw_data: Dict[str, Any]) -> None:
    now = time.time()
    async with _debounce_lock:
        entry = _debounce.get(key)
        if not entry:
            entry = _DebounceEntry(last_ts=now, messages=[text], last_raw_data=raw_data)
            _debounce[key] = entry
        else:
            entry.last_ts = now
            entry.messages.append(text)
            entry.last_raw_data = raw_data

        # Start a single background flusher
        if entry.task is None or entry.task.done():
            entry.task = asyncio.create_task(_debounce_flush_later(key))


async def _process_amo_message_impl(raw_data: Dict[str, Any], *, combined_text_override: Optional[str] = None) -> None:
    """Actual processing (previous process_amo_message implementation).

    If combined_text_override is provided, we use it instead of parsed message_text.
    """
    try:
        logger.info("Received amoCRM webhook data (impl): %s", raw_data)

        if not _event_present(raw_data, "message[add]"):
            logger.info("Ignoring webhook: not message[add].")
            return

        parsed = _parse_message_add(raw_data)
        logger.info("Parsed message add: %s", parsed)

        # NOTE: dedup + external check are already performed in process_amo_message
        # before enqueuing. We keep them here defensively in case _process_amo_message_impl
        # is called directly (bypass path).
        message_id = parsed.get("message_id") or parsed.get("msgid") or _dedup_key(raw_data)
        if not await _dedup_check_and_mark(message_id):
            logger.info("Dedup: message_id=%s already processed; skipping.", message_id)
            return

        if not _is_external_author(parsed.get("author_type")):
            logger.info("Skipping: non-external author_type=%s", parsed.get("author_type"))
            return

        message_text = (
            (combined_text_override if combined_text_override is not None else parsed.get("message_text"))
            or ""
        ).strip()
        pipeline_id = parsed.get("pipeline_id")
        sender_id = parsed.get("sender_id")

        # Step 1: Auth
        try:
            async with async_session_maker() as session:
                access_token = await get_valid_access_token(session)
        except HTTPException as e:
            if e.status_code == 401:
                detail = e.detail if isinstance(e.detail, dict) else {"detail": e.detail}
                logger.critical(
                    "amoCRM OAuth refresh failed (401). Manual re-authentication required. Detail: %s",
                    detail,
                )
                return
            logger.error("Failed to obtain amoCRM access token: %s", e.detail)
            return

        async with httpx.AsyncClient(timeout=20) as client:
            lead_id = parsed.get("lead_id")

            lead_obj: Optional[Dict[str, Any]] = None
            lead_name: Optional[str] = None

            # Step 3: If pipeline missing, try to discover from lead if we have it
            if lead_id:
                try:
                    lead_obj = await _fetch_lead_details(
                        client=client, access_token=access_token, lead_id=lead_id
                    )
                    if not pipeline_id:
                        pipeline_id = (
                            str(lead_obj.get("pipeline_id"))
                            if lead_obj.get("pipeline_id") is not None
                            else None
                        )
                    lead_name = str(lead_obj.get("name")) if lead_obj and lead_obj.get("name") else None
                except httpx.HTTPError:
                    logger.exception("Failed to fetch lead details for lead_id=%s", lead_id)

            # If lead is missing (unsorted scenario), ensure contact then create lead
            if not lead_id:
                if not pipeline_id:
                    pipeline_id = PIPELINE_IDS["UmarAI"]

                contact_id = parsed.get("contact_id")

                if not contact_id and sender_id:
                    try:
                        contact_id = await _search_contact_by_query(
                            client=client,
                            access_token=access_token,
                            query=sender_id,
                        )
                    except httpx.HTTPError:
                        logger.exception("Contact search failed for sender_id=%s", sender_id)
                        contact_id = None

                if not contact_id:
                    try:
                        contact_id = await _create_contact(
                            client=client,
                            access_token=access_token,
                            name=f"Instagram {sender_id or 'New'}",
                        )
                    except httpx.HTTPError:
                        logger.exception("Failed to create contact for sender_id=%s", sender_id)
                        contact_id = None

                initial_status_id = _initial_status_id_for_pipeline(pipeline_id)

                try:
                    lead_id = await _create_lead(
                        client=client,
                        access_token=access_token,
                        name="New Lead from Instagram",
                        pipeline_id=pipeline_id,
                        status_id=initial_status_id,
                        contact_id=contact_id,
                    )
                    logger.info(
                        "Created new lead. lead_id=%s pipeline_id=%s status_id=%s contact_id=%s",
                        lead_id,
                        pipeline_id,
                        initial_status_id,
                        contact_id,
                    )
                except httpx.HTTPError:
                    logger.exception("Failed to create lead for sender_id=%s", sender_id)
                    return

            if not lead_id:
                logger.error("Cannot proceed: lead_id is still missing.")
                return

            if not pipeline_id:
                pipeline_id = PIPELINE_IDS["UmarAI"]

            normalized_pipeline_id, after_reply_status_id = _select_pipeline(pipeline_id)

            # Determine current lead stage (status_id) — needed for UmarAI flow.
            current_status_id: Optional[str] = None
            if lead_obj and lead_obj.get("status_id") is not None:
                current_status_id = str(lead_obj.get("status_id"))
            elif 'initial_status_id' in locals() and initial_status_id:
                current_status_id = str(initial_status_id)

            # UmarAI stage-based automation
            is_umari = str(normalized_pipeline_id or pipeline_id) == str(PIPELINE_IDS["UmarAI"])
            umari_buy_intent_status = STATUS_IDS[PIPELINE_IDS["UmarAI"]].get("sotib_olmoqchi") or "83356002"

            # If lead already in buy-intent stage, we can skip bot replies completely.
            if is_umari and current_status_id and str(current_status_id) == str(umari_buy_intent_status):
                logger.info(
                    "Skipping UmarAI reply because lead is already in buy-intent status. lead_id=%s status_id=%s",
                    lead_id,
                    current_status_id,
                )
                return

            gemini_api_key = os.getenv("GEMINI_API_KEY")
            if not gemini_api_key:
                logger.error("GEMINI_API_KEY is not set; skipping AI reply generation.")
                return

            try:
                ai_response_text = await generate_ai_reply(
                    lead_id=str(lead_id),
                    pipeline_id=str(normalized_pipeline_id or pipeline_id),
                    current_message=message_text,
                    access_token=access_token,
                    gemini_api_key=gemini_api_key,
                    gemini_model=os.getenv("GEMINI_MODEL", "gemini-3-flash-preview"),
                    bot_user_ids=None,
                    chat_id=parsed.get("chat_id"),
                    conversation_id=parsed.get("conversation_id"),
                    lead_name=lead_name,
                    lead_status_id=current_status_id,
                )
            except Exception:
                logger.exception("AI generation failed. lead_id=%s pipeline_id=%s", lead_id, pipeline_id)
                return

            desired_status_id: Optional[str] = None
            if is_umari:
                parsed_json = parse_umari_llm_json(ai_response_text)
                if not parsed_json:
                    logger.error(
                        "UmarAI LLM response is not valid JSON. lead_id=%s raw=%r",
                        lead_id,
                        ai_response_text[:500],
                    )
                    return

                ai_response_text = (parsed_json.get("answer") or "").strip()
                desired_status_id = parsed_json.get("change_to_status_id")

                if not ai_response_text:
                    logger.info("UmarAI LLM returned empty answer; skipping send. lead_id=%s", lead_id)

            if desired_status_id:
                after_reply_status_id = str(desired_status_id)

            sent = False
            chat_id = parsed.get("chat_id")
            sender_id = parsed.get("sender_id")
            sender_name = raw_data.get("message[add][0][author][name]", "Client")

            # Try v2 API first (works for custom origin telegram and other channels)
            if chat_id and sender_id:
                try:
                    result = await send_message_reply(
                        conversation_id=str(chat_id),
                        client_id=str(sender_id),
                        client_name=str(sender_name),
                        message_text=ai_response_text,
                        silent=False,
                    )
                    sent = result is not None
                    logger.info("v2 custom origin send %s. lead_id=%s chat_id=%s",
                               "succeeded" if sent else "failed", lead_id, chat_id)
                except Exception:
                    logger.exception("amojo v2 custom origin send crashed. lead_id=%s", lead_id)
                    sent = False

            # Fallback: try v1 amojo message API (for old channels)
            if not sent:
                chat_id = parsed.get("chat_id")
                talk_id = parsed.get("talk_id")
                recipient_id = parsed.get("sender_id")
                contact_id = parsed.get("contact_id")
                account_id = raw_data.get("account[id]")

                if chat_id and talk_id and recipient_id and contact_id and account_id:
                    try:
                        sent = await send_amojo_message(
                            access_token=access_token,
                            chat_id=str(chat_id),
                            lead_id=int(lead_id),
                            recipient_id=str(recipient_id),
                            crm_dialog_id=int(talk_id),
                            crm_contact_id=int(contact_id),
                            crm_account_id=int(account_id),
                            text=ai_response_text,
                        )
                        if not sent:
                            async with async_session_maker() as session:
                                access_token = await get_valid_access_token(session)
                    except Exception:
                        logger.exception("amojo v1 send crashed. lead_id=%s", lead_id)
                        sent = False

            if not sent:
                try:
                    sent = await send_message_to_lead(
                        client=client,
                        access_token=access_token,
                        lead_id=str(lead_id),
                        contact_id=str(parsed.get("contact_id")) if parsed.get("contact_id") else None,
                        text=ai_response_text,
                    )
                except Exception:
                    logger.exception("Failed to send message via amo_api. lead_id=%s", lead_id)
                    sent = False

            if not sent:
                logger.error("AI reply generated, but sending failed. lead_id=%s", lead_id)

            if after_reply_status_id and sent:
                try:
                    async with async_session_maker() as session:
                        access_token = await get_valid_access_token(session)
                except HTTPException as e:
                    if e.status_code == 401:
                        logger.critical(
                            "amoCRM OAuth refresh failed during post-send status update. Manual re-auth required. Detail: %s",
                            e.detail if isinstance(e.detail, dict) else e.detail,
                        )
                        return
                    logger.error("Failed to refresh token before updating status: %s", e.detail)
                    return

                try:
                    await update_lead_status(
                        client=client,
                        access_token=access_token,
                        lead_id=lead_id,
                        status_id=after_reply_status_id,
                    )
                except httpx.HTTPError:
                    logger.exception(
                        "Failed to update status. lead_id=%s status_id=%s",
                        lead_id,
                        after_reply_status_id,
                    )

    except Exception:
        logger.exception("Unhandled error while processing amoCRM webhook impl")


async def process_amo_message(raw_data: Dict[str, Any]) -> None:
    """Unified background handler.

    Strategy:
    - Only react to message[add]
    - Ensure lead exists: use lead_id if present; otherwise lookup/create contact then create lead
    - Generate AI response (Gemini)
    - Send response back to amoCRM chat
    - Update lead status (optional)
    """
    try:
        logger.info("Received amoCRM webhook data: %s", raw_data)

        if not _event_present(raw_data, "message[add]"):
            logger.info("Ignoring webhook: not message[add].")
            return

        parsed = _parse_message_add(raw_data)
        logger.info("Parsed message add: %s", parsed)

        message_id = parsed.get("message_id") or parsed.get("msgid") or _dedup_key(raw_data)
        if not await _dedup_check_and_mark(message_id):
            logger.info("Dedup: message_id=%s already processed; skipping.", message_id)
            return

        # Critical safety: respond only to external
        if not _is_external_author(parsed.get("author_type")):
            logger.info("Skipping: non-external author_type=%s", parsed.get("author_type"))
            return

        message_text = (parsed.get("message_text") or "").strip()

        # Debounce only when lead_id exists (normal case). For unsorted message without lead_id,
        # bypass debounce so we can create lead and respond.
        if parsed.get("lead_id") and message_text:
            key = _debounce_key(parsed)
            await _queue_debounced_message(key=key, text=message_text, raw_data=raw_data)
            logger.info("Debounce queued message. key=%s", key)
            return

        await _process_amo_message_impl(raw_data)
        return

    except Exception:
        logger.exception("Unhandled error while processing amoCRM webhook background task")


async def _handle_webhook_request(request: Request, background_tasks: BackgroundTasks) -> Dict[str, str]:
    """Handle incoming webhook from amoCRM/amojo/connector.

    Providers sometimes hit this endpoint with GET (health-check) or send
    requests to /webhook/:scope_id. We accept those and just return ok.
    """

    # If it's a GET (verification/healthcheck), just respond.
    if request.method.upper() == "GET":
        return {"status": "ok"}

    # POST: Accept both form-data and JSON.
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        data_dict = await request.json()
        if not isinstance(data_dict, dict):
            data_dict = {"payload": data_dict}
    else:
        form_data = await request.form()
        data_dict = dict(form_data)

    background_tasks.add_task(process_amo_message, data_dict)
    return {"status": "ok"}


@router.get("/webhook")
async def amo_webhook_get(request: Request, background_tasks: BackgroundTasks) -> Dict[str, str]:
    return await _handle_webhook_request(request, background_tasks)


@router.post("/webhook")
async def amo_webhook_post(request: Request, background_tasks: BackgroundTasks) -> Dict[str, str]:
    return await _handle_webhook_request(request, background_tasks)


# Some connectors append "/:scope_id" to the webhook URL.
@router.get("/webhook/{scope_id}")
async def amo_webhook_scoped_get(scope_id: str, request: Request, background_tasks: BackgroundTasks) -> Dict[str, str]:
    return await _handle_webhook_request(request, background_tasks)


@router.post("/webhook/{scope_id}")
async def amo_webhook_scoped_post(scope_id: str, request: Request, background_tasks: BackgroundTasks) -> Dict[str, str]:
    return await _handle_webhook_request(request, background_tasks)

