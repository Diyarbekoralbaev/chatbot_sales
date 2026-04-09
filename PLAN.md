# Refactor Plan — Chatbot Sales (AmoCRM + Gemini)

**Status:** Waiting for user clarification before execution.
**Strategy:** Full rewrite into new clean structure, preserve old code in `old/` folder for reference, no in-place edits of production-tested paths.

---

## 1. Current state (pain points)

| File | Lines | Problem |
|---|---|---|
| `app/functions/webhook.py` | 801 | One giant file: routes + parsing + debounce + 3 fallback chains + lead creation + pipeline constants |
| `app/services/amojo_v2_send.py` | 332 | Dead — 352 origin mismatch, architecturally broken |
| `app/services/amojo_custom_origin.py` | 263 | Partially dead — only `get_chat_history` still used |
| `app/functions/amo_chat.py` | 179 | **Duplicate** of `services/amo_chat.py`, no imports anywhere |
| `app/services/amo_api.py` | 195 | Dead endpoints inside (`send_message_via_talks`, `send_message_via_events`) |
| `scripts/` | 17 files | Mostly one-shot debug/smoke scripts, obsolete |
| `.env` | 35 lines | Dead v2 config mixed with live config |
| `README.md` | 465 lines | Stale — describes old v2 custom-origin setup that doesn't work |

## 2. Target architecture — layered, SOLID

Dependencies flow one direction: `api` → `core` → `integrations` → `db`.

```
chatbot_sales/
├── app/
│   ├── main.py                          # FastAPI app assembly
│   ├── settings.py                      # Pydantic BaseSettings — all env vars
│   ├── logging_config.py                # structured logging setup
│   │
│   ├── api/                             # HTTP layer (thin routes, no logic)
│   │   ├── __init__.py
│   │   ├── webhook.py                   # POST /webhook
│   │   ├── oauth.py                     # GET /oauth/callback
│   │   └── tokens.py                    # GET /tokens (inspection)
│   │
│   ├── core/                            # Pure business logic
│   │   ├── __init__.py
│   │   ├── models.py                    # dataclasses: WebhookMessage, AIReply
│   │   ├── webhook_parser.py            # parse amoCRM form-data → WebhookMessage
│   │   ├── message_processor.py         # orchestrate: parse → AI → send → update
│   │   ├── dedup.py                     # message dedup (in-memory + TTL)
│   │   └── pipelines.py                 # pipeline/status constants
│   │
│   ├── integrations/
│   │   ├── __init__.py
│   │   ├── amocrm/
│   │   │   ├── __init__.py
│   │   │   ├── oauth.py                 # token refresh, DB-backed
│   │   │   ├── rest.py                  # REST v4: leads, contacts, talks, status
│   │   │   ├── chat.py                  # X-Auth-Token Chat API v1 send (PRIMARY)
│   │   │   └── history.py               # timeline + chat history fetch
│   │   └── gemini/
│   │       ├── __init__.py
│   │       ├── client.py                # Gemini SDK wrapper + retry
│   │       └── reply.py                 # high-level reply generator
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   ├── base.py                      # SQLAlchemy Base + engine
│   │   ├── session.py                   # async_session_maker
│   │   └── models.py                    # AmoCRMToken
│   │
│   └── prompts/                         # (unchanged)
│       ├── umari/
│       └── anamarket/
│
├── scripts/
│   ├── refresh_token.py                 # manual OAuth refresh
│   └── re_auth.py                       # initial OAuth bootstrap
│
├── old/                                 # preserved for reference
│   └── app_legacy/                      # entire old app/ moved here
│
├── tests/                               # (optional — confirm with user)
│   └── unit/
│
├── .env.example                         # documented template
├── .env                                 # (gitignored, user-maintained)
├── requirements.txt                     # pinned deps
├── README.md                            # full setup guide
├── PLAN.md                              # this file
└── CLAUDE.md                            # Claude Code hints
```

## 3. Principles applied

- **Single Responsibility** — each module owns ONE thing (parse, process, send, etc.)
- **Dependency Inversion** — `core/` depends on abstractions; `integrations/` are swappable
- **Immutable data** — parsed webhooks become dataclass instances, no mutation downstream
- **Fail fast** — Pydantic `BaseSettings` validates env on startup; no "env missing" errors at runtime
- **Structured logging** — key=value pairs for grep-ability
- **Small functions** — max ~40 lines, single level of abstraction
- **No god files** — longest file < 300 lines
- **Explicit imports** — no wildcard imports, no re-exports from `__init__.py` except public API

## 4. What stays functionally identical

- Webhook endpoint path (`POST /webhook`)
- X-Auth-Token send via `https://amojo.amocrm.ru/v1/chats/{scope_id}/{chat_id}/messages` (the ONE working path)
- OAuth token storage in PostgreSQL
- Gemini prompts (UmarAI, Anamarket) — moved as-is
- Pipeline/status hardcoding — extracted to a constants module but values unchanged
- Lead/contact auto-creation on unsorted messages

## 5. What gets removed

- `amojo_v2_send.py` — 352 dead path
- `amojo_custom_origin.py::send_bot_text_via_custom_origin` (send variant)
- `amo_api.py::send_message_via_talks` (404)
- `amo_api.py::send_message_via_events` (405)
- `amo_api.py::send_message_to_lead` (wraps the dead paths)
- `functions/amo_chat.py` duplicate
- Debounce machinery (already disabled)
- 14 obsolete scripts
- Dead env vars: all `AMOJO_V2_*`, `AMOCRM_ACCESS_TOKEN`, `AMOCRM_BOT_USER_IDS`

## 6. Execution phases

Each phase followed by **manual test from Telegram** to verify nothing is broken.

### Phase 0 — Backup
1. `git add -A && git commit -m "snapshot before refactor"`
2. Create branch `cleanup-refactor`
3. Move current `app/` → `old/app_legacy/`
4. Move current `scripts/` → `old/scripts_legacy/`

### Phase 1 — Skeleton
1. Create new `app/` skeleton with empty modules
2. `app/settings.py` with Pydantic BaseSettings
3. `app/logging_config.py`
4. `app/db/` (ported)
5. Bot starts without errors (empty webhook returns 200)

### Phase 2 — Integrations
1. `integrations/amocrm/oauth.py` — token lifecycle (port from old)
2. `integrations/amocrm/rest.py` — REST v4 helpers (trimmed)
3. `integrations/amocrm/chat.py` — X-Auth-Token send (port + clean)
4. `integrations/amocrm/history.py` — timeline/chat history
5. `integrations/gemini/client.py` — Gemini wrapper with retry (port + clean)
6. `integrations/gemini/reply.py` — reply generation orchestration

### Phase 3 — Core
1. `core/models.py` — dataclasses
2. `core/pipelines.py` — constants
3. `core/webhook_parser.py` — form-data → WebhookMessage
4. `core/dedup.py`
5. `core/message_processor.py` — orchestration

### Phase 4 — API
1. `api/webhook.py` — thin route
2. `api/oauth.py` — OAuth callback
3. `api/tokens.py` — token inspection
4. `app/main.py` — wire it up

### Phase 5 — Cleanup
1. Delete unused files in `old/` if not referenced
2. `.env.example` with full documentation
3. `README.md` rewrite
4. `requirements.txt` pin versions
5. Bot restart + end-to-end Telegram test

### Phase 6 — Commit
1. `git add -A && git commit -m "refactor: clean layered architecture"`
2. Tag: `v0.2.0-refactor`

---

## 7. Clarification questions

See bottom of this file / chat. Do not proceed without answers.
