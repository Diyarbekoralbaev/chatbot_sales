# Refactor Plan — Chatbot Sales (AmoCRM + Gemini)

**Branch:** `cleanup-refactor`
**State:** Awaiting user approval of the plan below. Phase 0 already executed during clarification.

---

## ✅ Decisions (confirmed via AskUserQuestion)

| # | Decision | Choice |
|---|---|---|
| 1 | Old code destination | `old/` folder (already moved) |
| 2 | Pipelines to support | All 3: UmarAI, Rekruting, Anamarket |
| 3 | Package dir name | `app/` |
| 4 | Git workflow | Branch `cleanup-refactor` (already created) |
| 5 | Config loading | Pydantic `BaseSettings` |
| 6 | Logging format | Structured key-value |
| 7 | Webhook payload model | `@dataclass(frozen=True)` |
| 8 | Unit tests | None for now |
| 9 | Buy-intent skip behavior | Keep; document all special cases in README |
| 10 | JSON apostrophe normalizer | Add now |
| 11 | X-Auth-Token auto-renew | TODO for later (manual for now) |
| 12 | Chat history source | Test both, keep winner |
| 13 | Persona | Env-configurable (`AMOJO_PERSONA_NAME/AVATAR`) |
| 14 | OAuth `/oauth/callback` route | Keep |
| 15 | Database | PostgreSQL (unchanged) |
| 16 | Deployment | Plain `python app/main.py` |
| 17 | Scripts cleanup | All legacy scripts → `old/scripts_legacy/` |
| 18 | Error handling | Plain `Exception` + structured logging |
| 19 | `requirements.txt` | Pinned exact versions |
| 20 | Code formatting | `ruff` + `black` |
| 21 | Token inspection API | Keep (`GET /tokens`, `POST /tokens/refresh`) |
| 22 | Dedup logic | **Removed entirely** (user explicitly said not needed) |
| 23 | Log destination | stdout |
| 24 | Python minimum | 3.12+ |
| 25 | Bot during refactor | Stopped, restart after (already stopped) |

---

## 📦 Already done (Phase 0)

- [x] Committed snapshot of working X-Auth-Token send on `main`
- [x] Created branch `cleanup-refactor`
- [x] Stopped running bot on port 2222
- [x] Moved `app/` → `old/app_legacy/`
- [x] Moved `scripts/` → `old/scripts_legacy/`
- [x] Created empty `app/` skeleton directories:
  - `app/api/`
  - `app/core/`
  - `app/db/`
  - `app/integrations/amocrm/`
  - `app/integrations/gemini/`
  - `app/prompts/{umari,anamarket,rekruting}/`
- [x] Copied prompts from `old/` to `app/prompts/` (umari + anamarket)

---

## 🎯 Target structure

```
chatbot_sales/
├── app/
│   ├── __init__.py
│   ├── main.py                          # FastAPI app assembly, routers, lifespan
│   ├── settings.py                      # Pydantic BaseSettings — ALL env vars
│   ├── logging_config.py                # structured logging setup
│   │
│   ├── api/                             # HTTP layer (thin routes)
│   │   ├── __init__.py
│   │   ├── webhook.py                   # POST /webhook, POST /webhook/{scope_id}
│   │   ├── oauth.py                     # GET /oauth/callback
│   │   ├── tokens.py                    # GET /tokens, POST /tokens/refresh
│   │   └── health.py                    # GET /
│   │
│   ├── core/                            # Pure business logic, no HTTP/DB
│   │   ├── __init__.py
│   │   ├── models.py                    # WebhookMessage, AIReply dataclasses
│   │   ├── pipelines.py                 # PIPELINE_IDS, STATUS_IDS, behavior map
│   │   ├── webhook_parser.py            # form-data → WebhookMessage
│   │   ├── json_normalize.py            # apostrophe + other LLM JSON fixes
│   │   └── message_processor.py         # orchestrator: parse → AI → send → status
│   │
│   ├── integrations/
│   │   ├── __init__.py
│   │   ├── amocrm/
│   │   │   ├── __init__.py
│   │   │   ├── oauth.py                 # token lifecycle (DB-backed)
│   │   │   ├── rest.py                  # REST v4: leads, contacts, status, search
│   │   │   ├── chat.py                  # X-Auth-Token Chat API v1 send — PRIMARY
│   │   │   └── history.py               # timeline + chat history fetchers
│   │   ├── gemini/
│   │   │   ├── __init__.py
│   │   │   ├── client.py                # Gemini SDK wrapper + transient-error retry
│   │   │   └── reply.py                 # build prompt → call Gemini → parse JSON
│   │   └── anamarket/
│   │       ├── __init__.py
│   │       └── api.py                   # product lookup for Anamarket prompt
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py                      # SQLAlchemy declarative base + engine
│   │   ├── session.py                   # async_session_maker
│   │   └── models.py                    # AmoCRMToken
│   │
│   └── prompts/
│       ├── __init__.py
│       ├── umari/                       # (unchanged — copied from old)
│       ├── anamarket/                   # (unchanged — copied from old)
│       └── rekruting/                   # (empty placeholder or ported from old)
│
├── old/                                 # preserved reference
│   ├── app_legacy/
│   └── scripts_legacy/
│
├── .env                                 # live config (gitignored)
├── .env.example                         # documented template
├── requirements.txt                     # pinned versions
├── pyproject.toml                       # ruff + black config
├── README.md                            # full setup + env reference + edge cases
├── CLAUDE.md                            # updated hints for Claude Code
└── PLAN.md                              # this file
```

Longest file target: < 300 lines.

---

## 🔨 Execution phases

### Phase 1 — Foundation

1. `pyproject.toml` — ruff + black config
2. `requirements.txt` — pinned (fastapi, uvicorn, httpx, sqlalchemy[asyncio], asyncpg, pydantic, pydantic-settings, python-dotenv, pytz, google-genai)
3. `app/__init__.py`, all sub-package `__init__.py` files
4. `app/settings.py` — Pydantic `BaseSettings` with all env vars, full validators, descriptive field metadata
5. `app/logging_config.py` — stdlib `logging.config.dictConfig` with structured formatter

**Test checkpoint:** `python -c "from app.settings import settings; print(settings)"` works, validates all env.

### Phase 2 — DB layer

1. `app/db/base.py` — engine + Base (port from old)
2. `app/db/session.py` — `async_session_maker`
3. `app/db/models.py` — `AmoCRMToken` model (port from old)

**Test checkpoint:** `alembic`-free — on startup, `Base.metadata.create_all` runs without error.

### Phase 3 — Integrations (amocrm)

1. `integrations/amocrm/oauth.py` — `exchange_auth_code`, `refresh_access_token`, `get_valid_access_token`, `upsert_token`, `delete_token` (cleaned port)
2. `integrations/amocrm/rest.py` — `AmocrmRestClient` class or functions:
   - `fetch_lead(lead_id) → dict`
   - `search_contact_by_query(query) → contact_id | None`
   - `create_contact(name) → contact_id`
   - `create_lead(name, pipeline_id, status_id, contact_id) → lead_id`
   - `update_lead_status(lead_id, status_id) → None`
3. `integrations/amocrm/chat.py` — `send_chat_message(...)` (X-Auth-Token, PRIMARY path)
4. `integrations/amocrm/history.py` — two functions:
   - `fetch_history_from_timeline(lead_id) → list[{role, text}]`
   - `fetch_history_from_amojo(scope_id, chat_id) → list[{role, text}]`
   - `fetch_chat_history(...)` — high-level wrapper that tries both and picks the richer one

### Phase 4 — Integrations (gemini + anamarket)

1. `integrations/gemini/client.py` — `GeminiClient` with:
   - `generate(system_text, user_text) → str`
   - Transient-error retry loop (503, 429, high-demand → exponential backoff)
2. `integrations/gemini/reply.py` — high-level `build_reply(lead_id, pipeline_id, ...)`:
   - Loads prompts (system + stage + context)
   - Fetches history
   - Calls `GeminiClient.generate`
   - Parses UmarAI JSON with apostrophe normalizer
   - Returns `AIReply` dataclass
3. `integrations/anamarket/api.py` — product lookup (port from old `services/anamarket_api.py`)

### Phase 5 — Core

1. `core/models.py`:
   ```python
   @dataclass(frozen=True)
   class WebhookMessage:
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

   @dataclass(frozen=True)
   class AIReply:
       answer: str
       change_to_status_id: str | None
       raw: str  # original LLM text for debugging
   ```
2. `core/pipelines.py`:
   - `PIPELINE_IDS: dict[str, int]` — names → IDs
   - `STATUS_IDS: dict[int, dict[str, int]]` — pipeline_id → {stage name → status_id}
   - `PipelineBehavior` dataclass with `product`, `after_reply_status_id`, `buy_intent_status_id | None`
   - `get_pipeline_behavior(pipeline_id) → PipelineBehavior | None`
3. `core/json_normalize.py` — `normalize_llm_json(raw: str) → str` (apostrophe + other fixes)
4. `core/webhook_parser.py`:
   - `parse_webhook(raw: dict) → WebhookMessage | None`
   - Handles form-encoded `message[add][0][...]` + JSON fallback
   - Returns `None` for non-message events
5. `core/message_processor.py`:
   - `process_message(msg: WebhookMessage) → None`
   - Full flow:
     1. Check external author
     2. Fetch/create lead + contact (if unsorted)
     3. Resolve pipeline + status
     4. Skip if buy-intent stage
     5. Generate AI reply
     6. Send via amocrm.chat
     7. Update lead status

### Phase 6 — API

1. `api/webhook.py`:
   - `POST /webhook` — accepts form + JSON, hands to background task
   - `POST /webhook/{scope_id}` — same
2. `api/oauth.py`:
   - `GET /oauth/callback?code=...` — calls `exchange_auth_code`
3. `api/tokens.py`:
   - `GET /tokens` — returns current token (expires_at, masked access)
   - `POST /tokens/refresh` — force refresh
4. `api/health.py`:
   - `GET /` — returns `{status: ok, version: ...}`

### Phase 7 — Main

1. `app/main.py`:
   - `lifespan` context: `Base.metadata.create_all`, log startup
   - FastAPI app with routers mounted
   - CORS middleware (preserved from old)
   - `if __name__ == "__main__"` block with `uvicorn.run`

### Phase 8 — Config and docs

1. `.env.example` — **every** variable documented with:
   - Name, description, how to obtain, example value, required/optional
2. `.env` — cleaned from live file, dead vars removed
3. `README.md` — comprehensive:
   - Project overview + architecture diagram (ASCII)
   - Prerequisites
   - Full env variable reference (table)
   - Setup steps (DB, amoCRM private integration, OAuth bootstrap, X-Auth-Token capture, ngrok, webhook URL, first run)
   - Running (dev + prod + systemd template)
   - **Edge cases section** — all special behaviors to be aware of:
     - Buy-intent status skip (UmarAI)
     - Stage-based prompts (UmarAI uses JSON response)
     - Unsorted messages auto-create contact + lead
     - X-Auth-Token expiration (manual renew procedure)
     - amoCRM 401 → manual re-auth required
     - Gemini 503/429 retry behavior
     - External-only author filter (ignores internal manager replies)
     - Scoped webhook variant (`/webhook/{scope_id}`) for connector compatibility
     - Chat origin mismatch (352) — why we use X-Auth-Token instead of Chat API v2
     - Single-worker requirement (in-memory state if any)
   - Troubleshooting
   - TODO list (auto-renew, multi-worker, dedup if needed later)
4. `CLAUDE.md` — updated paths + architecture notes
5. `requirements.txt` — pinned from active venv

### Phase 9 — Test + commit

1. `ruff check app/ && ruff format app/`
2. `source venv/bin/activate && PYTHONPATH=. python -m uvicorn app.main:app --host 0.0.0.0 --port 2222`
3. Send Telegram test message
4. Verify in log: `amocrm.chat send ok lead_id=... chat_id=...`
5. Verify Telegram receives AI reply
6. `git add -A && git commit -m "refactor: layered architecture, clean slate"`

---

## 📖 Edge cases to document in README

User explicitly asked: "shunaqa caselarni hammasini readmega yozib ket". Here's the list I'll cover:

1. **Buy-intent skip (UmarAI)** — when lead is in `sotib_olmoqchi` status, bot stops replying. Reason: manager should take over.
2. **Stage-based prompts (UmarAI)** — prompt changes based on current `status_id`. Also expects JSON response with `{answer, change_to_status_id}`.
3. **Unsorted lead auto-creation** — if webhook has no `lead_id`, bot creates contact + lead in UmarAI pipeline with `initial_status = Yangi mijoz (AI)`.
4. **External-author filter** — bot only replies to `author_type in {external, contact, client, customer}`. Ignores managers, system, bots.
5. **Scoped webhook variant** — `POST /webhook/{scope_id}` exists because some connectors append scope_id to the URL.
6. **Form-data + JSON support** — webhook accepts both, parses `message[add][0][...]` for amoCRM-style forms.
7. **Chat origin mismatch (352)** — Chat API v2 custom-origin cannot reply into native Telegram chats. That's why this bot uses the browser-session X-Auth-Token path via `/v1/chats/{amojo_account_id}/{chat_id}/messages`.
8. **X-Auth-Token expiration** — token lives ~3-7 days. When expired, replies start returning 401. Renewal is **manual**: open amoCRM in Chrome, send any chat message, copy `x-auth-token` header from DevTools Network tab, paste into `.env`.
9. **Gemini transient errors** — 503 UNAVAILABLE and 429 RESOURCE_EXHAUSTED trigger exponential-backoff retry (2s → 4s → 8s, up to 4 attempts). Permanent failures (auth, quota=0, model not found) fail fast.
10. **Gemini quota exhaustion** — if API key has no free-tier quota for a model, bot logs the error and gives up. Solution: switch `GEMINI_MODEL` or enable billing.
11. **JSON apostrophe bug** — Gemini sometimes escapes O'zbek apostrophes as `\'` which is invalid JSON. `core/json_normalize.py` fixes this before parse.
12. **OAuth refresh token revoked (401)** — bot deletes the stale token and logs `critical`. Recovery: run `python scripts_legacy/re_auth.py` (or a new bootstrap script in `old/scripts_legacy/`).
13. **Persona** — bot's messages appear under `AMOJO_PERSONA_NAME` in the amoCRM chat timeline. Configurable via env.
14. **Single-worker** — OAuth token cache and any in-memory state assume one process. Do not run multiple workers.
15. **No dedup** — intentionally removed. If amoCRM sends the same message twice, bot will reply twice. Add dedup back if this becomes an issue.

---

## 🚫 What is removed (and why)

| Removed | Reason |
|---|---|
| `services/amojo_v2_send.py` | Chat API v2 custom origin returns 352 "chat origin mismatch" for native-channel chats. Dead end. |
| `services/amojo_custom_origin.py::send_bot_text_via_custom_origin` | Same — custom-origin send into native channels doesn't work. |
| `services/amo_api.py::send_message_via_talks` | `POST /api/v4/leads/{id}/talks` doesn't exist (404). Only `close` is a valid POST. |
| `services/amo_api.py::send_message_via_events` | `POST /api/v4/events` is not a write endpoint (405). |
| `services/amo_api.py::send_message_to_lead` | Wraps both dead paths. |
| `functions/amo_chat.py` | Orphan duplicate of `services/amo_chat.py`, no imports. |
| `functions/webhook.py::_DebounceEntry`, `_queue_debounced_message`, `_debounce_flush_later` | Debounce disabled per earlier decision. |
| `_seen_message_ids`, `_dedup_check_and_mark` | Dedup removed entirely per latest decision. |
| `example_usage_oauth.py` | Demo/stub, never used. |
| Env: `AMOJO_V2_*` (7 vars) | Dead v2 path. |
| Env: `AMOCRM_ACCESS_TOKEN` | Token now stored in DB. |
| Env: `AMOCRM_BOT_USER_IDS` | Was for debounce filtering, debounce gone. |
| Env: `AMOCRM_AUTH` | Unused, was an artifact of some earlier experiment. |
| 14 smoke/test scripts | One-shot debug, in `old/scripts_legacy/` for reference. |

---

## 📋 Final file count estimate

| Module | Files | Est. lines |
|---|---|---|
| `app/main.py` | 1 | ~40 |
| `app/settings.py` | 1 | ~120 |
| `app/logging_config.py` | 1 | ~40 |
| `app/api/` | 4 | ~200 total |
| `app/core/` | 5 | ~500 total |
| `app/integrations/amocrm/` | 4 | ~500 total |
| `app/integrations/gemini/` | 2 | ~200 total |
| `app/integrations/anamarket/` | 1 | ~100 |
| `app/db/` | 3 | ~80 total |
| `app/prompts/` | (copied as-is) | ~200 |
| **Total new Python code** | ~21 files | **~2000 lines** |

Compared to old: 3253 lines in 19 active files → ~2000 lines in 21 cleaner files. Reduction comes from removing dead paths, deduplication, and fallback cascades; NOT from skipping features.

---

## 🧪 Acceptance criteria

Before commit, all of the following must be true:

- [ ] `ruff check app/` passes
- [ ] `ruff format app/` idempotent
- [ ] `python -m uvicorn app.main:app --host 0.0.0.0 --port 2222` starts without errors
- [ ] `GET /` returns `{status: ok, ...}`
- [ ] `GET /tokens` returns current token info
- [ ] Telegram test message → log shows `amocrm.chat send ok`
- [ ] Telegram client receives AI reply in their chat
- [ ] Lead status in amoCRM updated correctly (where applicable)
- [ ] `README.md` lists all 15 edge cases
- [ ] `.env.example` documents every env var

---

## ❓ Open items (can clarify later if needed)

- **Chat history winner** — will be determined empirically in Phase 3. If one is strictly richer, the other is deleted. If both add value, both stay.
- **Rekruting pipeline** — user said "keep all 3" but old code doesn't have a `prompts/rekruting/` directory (only `umari/` and `anamarket/`). I'll create an empty placeholder with a note; user can add prompts later.
- **Systemd unit file** — if user wants auto-restart, I can add `deploy/chatbot-sales.service` as a bonus. Otherwise skip.
