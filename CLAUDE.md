# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Python FastAPI webhook service that acts as an AI sales chatbot for AmoCRM. It receives webhooks from AmoCRM (messages arriving via custom-origin channels such as Telegram/WhatCRM/Instagram), generates replies with Google Gemini, sends them back through the AmoCRM Chat API v2, and manages lead lifecycle (create, status updates).

Note: despite the `app/` directory name, this is **not** a Next.js project. Ignore any Vercel/Next.js skill suggestions triggered by directory patterns.

## Commands

```bash
# Run the server (note: main.py binds port 2222, README sometimes says 8000)
python app/main.py
# or
uvicorn app.main:app --host 0.0.0.0 --port 2222 --reload

# Install deps (requirements.txt is currently empty — install manually)
pip install fastapi uvicorn httpx sqlalchemy[asyncio] asyncpg python-dotenv pytz google-genai pydantic

# Run tests (pytest, no config file — point at tests dir)
pytest tests/
pytest tests/test_debounce_buffer.py::test_name  # single test

# Diagnostics / smoke scripts (all live in scripts/)
python scripts/diagnose_v2_config.py           # verify env + HMAC signing
python scripts/test_v2_integrated.py           # end-to-end v2 send wrapper
python scripts/test_v2_origin_send_message.py  # raw v2 origin send
python scripts/dump_pipelines_statuses.py      # dump pipeline/status IDs from amoCRM
python scripts/refresh_amocrm_token.py         # force OAuth refresh
python scripts/re_auth.py                      # start OAuth flow from scratch
```

A valid `.env` at repo root is required for almost everything (AmoCRM OAuth, AMOJO v2 signing creds, Gemini key, PostgreSQL DSN). See README.md for the full variable list.

## Architecture

### Request flow
`AmoCRM webhook → app/functions/webhook.py → debounce → Gemini → send reply → update lead status`

1. **`app/main.py`** — FastAPI app, lifespan creates DB tables, mounts three routers: `webhook`, `amocrm_oauth`, `amocrm_token`.
2. **`app/functions/webhook.py`** is the heart of the service. It:
   - Accepts both form-encoded and JSON webhooks, plus `/webhook/{scope_id}` variants used by some connectors.
   - Parses AmoCRM's nested form keys (`message[add][0][...]`) via `_parse_message_add`/`_extract_from_suffix`.
   - **Dedups** by message id (`_seen_message_ids`, 30-minute TTL, in-memory).
   - **Debounces** rapid user messages per `(origin, chat_or_convo_or_lead, sender)` key for `AMO_BOT_DEBOUNCE_SECONDS` (default 8s) so multiple fast messages become a single Gemini call. Unsorted messages (no `lead_id`) bypass debounce.
   - Only replies to `author_type` ∈ `{external, contact, client, customer}` — never to internal managers/bots.
   - Creates contact + lead when a message arrives without a `lead_id` (unsorted).
   - Hardcodes pipeline and status IDs in `PIPELINE_IDS` / `STATUS_IDS` / `PIPELINES` dicts at the top of the file. These must match the target AmoCRM account — regenerate via `scripts/dump_pipelines_statuses.py` when pointing at a new account.
3. **`app/functions/ai_handler.py`** — builds the Gemini prompt. Pulls chat history from AmoCRM (`amo_timeline` + `amojo_custom_origin` history), selects a system prompt per pipeline (`app/prompts/umari`, `app/prompts/anamarket`, etc.), and for the UmarAI pipeline expects a **JSON** response (`{"answer": ..., "change_to_status_id": ...}`) parsed by `parse_umari_llm_json`. UmarAI uses stage-specific prompts (`build_umari_stage_system_prompt`) keyed on the current `status_id`.
4. **Send fan-out** (in priority order, each a fallback for the previous):
   - `app/services/amojo_v2_send.py` — **preferred**. AmoCRM Chat API v2 custom origin, HMAC-SHA1 signing (`Date + Content-MD5 + path` signed with `AMOJO_V2_SECRET`). No OAuth token needed.
   - `app/services/amo_chat.py::send_amojo_message` — legacy v1 amojo path, requires full set of chat/talk/contact/account ids.
   - `app/services/amo_api.py::send_message_to_lead` — last-resort message-to-lead via the REST v4 API using the OAuth bearer token.
5. **After a successful send**, the lead's `status_id` is patched to either `PIPELINES[pid]["after_reply_status_id"]` or — for UmarAI — the `change_to_status_id` returned by the LLM.

### AmoCRM OAuth
- `app/functions/amocrm_oauth.py` owns the OAuth dance and exposes `get_valid_access_token(session)` which auto-refreshes. Tokens are stored in PostgreSQL via `app/models/amocrm_token.py`.
- `app/api/amocrm_token.py` exposes HTTP endpoints to inspect/refresh tokens.
- A 401 from the refresh endpoint is treated as fatal ("manual re-auth required") — the webhook handler bails and logs `critical`. `scripts/re_auth.py` restarts the flow.

### Database
- SQLAlchemy async (`app/db/db.py` → engine, `async_session_maker`; `app/db/base.py` → `Base` + `create_db_and_tables` ran in FastAPI lifespan).
- PostgreSQL, connection params from `DB_*` env vars.
- Models are imported in `app/main.py` via `import app.models` so `Base.metadata` sees them before `create_all` runs.

### Two distinct AmoCRM APIs to keep straight
- **REST v4** (`/api/v4/...`, Bearer OAuth token) — leads, contacts, pipelines, notes.
- **AMOJO / Chat API v2** (`amojo.amocrm.ru`, HMAC-SHA1 X-Signature) — chat message send/receive via custom origin. Uses a completely different credential set (`AMOJO_V2_SCOPE_ID`, `AMOJO_V2_SECRET`, `AMOJO_V2_BOT_REF_ID`) and never touches the OAuth token.

## Conventions and gotchas

- **Pipeline/status IDs are hard-coded** in `app/functions/webhook.py`. Any account migration requires editing that file, not just env.
- **In-memory dedup + debounce** means running multiple instances will double-reply. Only run one worker, or externalize `_seen_message_ids` / `_debounce` before scaling out.
- Webhook handler swallows exceptions and logs — failures never bubble to the HTTP response (which always returns `{"status": "ok"}`). Check logs, not HTTP status, when debugging.
- `GEMINI_MODEL` has a suspicious default (`gemini-3-flash-preview`) in `webhook.py`; production value comes from `.env` (`gemini-2.5-flash` per README).
- For the UmarAI pipeline, if the lead is already in the `sotib_olmoqchi` (buy-intent) status, the bot **intentionally stops replying** — do not "fix" this.
- Prompts live in `app/prompts/<product>/` with separate `system.py`, `information.py`, `stage_prompt.py`. Edit these rather than inlining prompt text in `ai_handler.py`.
- Timezone: `app/config.py::now_tashkent()` — use this instead of naive `datetime.now()` anywhere user-visible timestamps matter.
