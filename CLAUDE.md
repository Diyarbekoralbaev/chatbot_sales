# CLAUDE.md

Guidance for Claude Code when working on this repository.

## Project

Python FastAPI service that acts as an AI sales chatbot for amoCRM. It receives webhooks from amoCRM (messages arriving via native connectors like Telegram), generates replies with Google Gemini, sends them back via the **amoCRM Chat API v1 browser-session endpoint** (`X-Auth-Token`), and advances lead pipeline stages.

**Not a Next.js project.** The `app/` directory name triggers some Vercel/Next.js Claude Code skill suggestions — always ignore those.

## Key architectural rule

The **only working reply path** is:

```
POST https://amojo.amocrm.ru/v1/chats/{AMOJO_SCOPE_ID}/{chat_id}/messages
X-Auth-Token: <browser session token>
```

Do NOT re-introduce Chat API v2 custom-origin (`POST /v2/origin/custom/{scope_id}`). It returns `400 error_sub_code 352 "chat origin mismatch"` for any chat that arrived through a native amoCRM connector. This is documented architectural behavior, not a bug. The legacy `old/app_legacy/services/amojo_v2_send.py` exists only for reference.

## Commands

```bash
# Run (dev with reload)
source venv/bin/activate
PYTHONPATH=. python -m uvicorn app.main:app --host 0.0.0.0 --port 2222 --reload

# Run (plain)
python app/main.py

# Lint + format
ruff check app/
ruff format app/

# Scripts (token bootstrap / refresh) — live in old/scripts_legacy/
python old/scripts_legacy/re_auth.py
python old/scripts_legacy/refresh_amocrm_token.py
```

## Directory layout

```
app/
├── main.py                # FastAPI assembly + lifespan + uvicorn entry
├── settings.py            # Pydantic BaseSettings — ALL env vars
├── logging_config.py      # structured stdout logging
├── api/                   # thin HTTP routes
│   ├── webhook.py         #   POST /webhook(/{scope_id})
│   ├── oauth.py           #   GET  /oauth/callback
│   ├── tokens.py          #   GET/POST/DELETE /tokens
│   └── health.py          #   GET  /
├── core/                  # pure business logic (no HTTP, no DB)
│   ├── models.py          #   WebhookMessage, AIReply, ResolvedLead dataclasses
│   ├── pipelines.py       #   PIPELINE_IDS, STATUS_IDS, PIPELINE_BEHAVIORS
│   ├── webhook_parser.py  #   form-data → WebhookMessage; external author filter
│   ├── json_normalize.py  #   apostrophe fix + UmarAI JSON parser
│   ├── status_router.py   #   initial_status_for, should_skip_buy_intent, next_status_after_reply
│   ├── prompt_builder.py  #   per-pipeline prompt assembly; Anamarket product injection
│   ├── lead_resolver.py   #   resolve existing lead or auto-create for unsorted
│   ├── reply_generator.py #   history → prompt → Gemini → AIReply
│   └── message_processor.py #   thin orchestrator
├── integrations/
│   ├── amocrm/
│   │   ├── client.py      #   shared httpx factories (REST v4 + amojo)
│   │   ├── oauth.py       #   token lifecycle (DB-backed)
│   │   ├── rest.py        #   leads/contacts/status REST v4
│   │   ├── chat.py        #   X-Auth-Token v1 send (PRIMARY)
│   │   └── history.py     #   timeline + amojo history, parallel + winner log
│   ├── gemini/
│   │   └── client.py      #   GeminiClient with transient-error retry
│   └── anamarket/
│       └── api.py         #   product lookup for Anamarket prompt
├── db/
│   ├── base.py            #   Base + engine
│   ├── session.py         #   async_session_maker + get_session dep
│   └── models.py          #   AmoCRMToken
└── prompts/               #   Gemini system prompts per pipeline
```

## Layer dependencies (do not cross)

```
api → core → integrations → db
```

- `api/` is THIN. Parse request, dispatch to `core/`. Return fast.
- `core/` imports from `integrations/` and `db/`, but never from `api/`.
- `integrations/` is dumb I/O. Knows about URLs, signing, retries; knows NOTHING about pipelines or prompt logic.
- `db/` is the lowest layer. Just SQLAlchemy.

When adding a new feature, ask: does it belong in `core/` (business rule) or `integrations/` (external system detail)?

## Must-preserve behaviors (easy to break during refactors)

1. **Buy-intent skip** — `status_router.should_skip_buy_intent()`. UmarAI leads in status `83356002` exit BEFORE Gemini. Do not invert.
2. **UmarAI stage-specific prompts** with hardcoded status IDs `83355998 / 83496050 / 83356002`. Source of truth: `app/prompts/umari/stage_prompt.py`.
3. **UmarAI JSON response parsing** — LLM returns `{"answer": "...", "change_to_status_id": "..."}`. Typo keys `answser` / `change_to_status` are normalized. Invalid-JSON apostrophe escapes are fixed. See `core/json_normalize.py`.
4. **External-author filter** — reply only if `author_type ∈ {external, contact, client, customer}`.
5. **Status update only on successful send** — the orchestrator updates `status_id` ONLY when `chat.send_chat_message` returned True.
6. **Scoped webhook route** — `POST /webhook/{scope_id}` exists; do not remove.
7. **Anamarket product lookup** — `prompt_builder._build_anamarket` calls `fetch_product_by_flow()` when lead name matches `/Buyurtma raqami:\s*(\S+)/`.
8. **Chat history comparison** — `history.fetch_chat_history` runs both sources in parallel and logs `history.compare` so we can eventually pick a winner.

## Intentionally absent

- **Dedup** — removed per explicit decision. Duplicate webhooks → duplicate replies. Add back only if it becomes a real problem.
- **Debounce** — removed. Each message is handled individually.
- **Multi-worker support** — module-level state assumes one process.

## Environment variables

All loaded through `app/settings.py` via Pydantic `BaseSettings`. Strict, fail-fast validation on import. Full reference and capture instructions in `.env.example` and `README.md`.

## Logging

Structured key-value via `logging_config.KeyValueFormatter`. Call sites use `extra={"key": "value"}`:

```python
logger.info("amocrm.chat.send ok", extra={"lead_id": 123, "chat_id": "abc"})
```

Output:
```
2026-04-09 23:39:46 INFO  app.integrations.amocrm.chat amocrm.chat.send ok lead_id=123 chat_id=abc
```

Standard log event prefixes used throughout:
- `app.*` — lifespan
- `webhook.*` — HTTP layer
- `processor.*` — orchestrator decisions
- `lead.*` — lead_resolver
- `history.*` — history source selection
- `gemini.*` — Gemini client
- `amocrm.chat.*` — chat send
- `amocrm.rest.*` — REST v4 helpers
- `amocrm.oauth.*` — OAuth lifecycle

## Ignored Claude Code skill triggers

The Vercel plugin aggressively matches `app/**`, `api/**`, `.env*`, and similar patterns. EVERY triggered skill (nextjs, next-cache-components, vercel-functions, env-vars, bootstrap, etc.) is a false positive for this project. Always ignore them.
