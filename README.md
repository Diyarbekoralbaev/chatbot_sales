# chatbot-sales

A Python FastAPI service that turns an amoCRM account into an AI sales chatbot powered by Google Gemini. It listens for incoming chat webhooks from amoCRM (Telegram, WhatsApp, Instagram — any channel amoCRM's native integrations bring in), generates a contextual reply with Gemini, sends the reply back into the exact same chat via a browser-session `X-Auth-Token`, and advances the lead's pipeline stage.

## Why this architecture

Most amoCRM bot integrations go through **Chat API v2 custom-origin** (`POST /v2/origin/custom/{scope_id}`). That path **does not work** when the message arrived via amoCRM's own Telegram / WhatsApp connector — amoCRM returns `400 VALIDATION_ERROR error_sub_code 352 "chat origin mismatch"`, because the chat belongs to the native channel's scope, not yours.

The only reliable code-level path that preserves manager-style replies into native channels is the **browser-session v1 endpoint**:

```
POST https://amojo.amocrm.ru/v1/chats/{amojo_account_id}/{chat_id}/messages
X-Auth-Token: <browser session token from a real manager>
```

That's what this bot uses. Every other channel send path is intentionally absent.

## Request flow

```
 ┌──────────────┐   webhook   ┌──────────────────┐
 │ amoCRM (TG)  │───────────▶ │  FastAPI /webhook│
 └──────────────┘             └────────┬─────────┘
                                       │ parse + filter (external author only)
                                       ▼
                              ┌─────────────────┐
                              │  lead_resolver  │──▶ REST v4 (fetch / create lead+contact)
                              └────────┬────────┘
                                       │
                                       ▼
                              ┌─────────────────┐
                              │  status_router  │── skip if buy-intent? ──▶ return
                              └────────┬────────┘
                                       │
                                       ▼
                              ┌─────────────────┐
                              │ reply_generator │──▶ history.compare (timeline + amojo)
                              │                 │──▶ prompt_builder (stage-aware)
                              │                 │──▶ Gemini (retry on 503/429)
                              │                 │──▶ json_normalize (apostrophe fix)
                              └────────┬────────┘
                                       │
                                       ▼
                              ┌──────────────────┐
                              │ amocrm.chat.send │──▶ v1 X-Auth-Token endpoint
                              └────────┬─────────┘
                                       │ only on success
                                       ▼
                              ┌──────────────────┐
                              │  REST v4 PATCH   │ lead.status_id
                              └──────────────────┘
```

## Project layout

```
app/
├── main.py                # FastAPI assembly, lifespan, uvicorn entry
├── settings.py            # Pydantic BaseSettings — ALL env vars
├── logging_config.py      # structured stdout logging
├── api/                   # HTTP routes (thin)
│   ├── webhook.py
│   ├── oauth.py           # /oauth/callback
│   ├── tokens.py          # /tokens inspection
│   └── health.py          # /
├── core/                  # pure business logic, no HTTP/DB
│   ├── models.py          # dataclasses: WebhookMessage, AIReply, ResolvedLead
│   ├── pipelines.py       # pipeline/status ID constants + behavior map
│   ├── webhook_parser.py  # form-data → WebhookMessage
│   ├── json_normalize.py  # apostrophe + UmarAI JSON parser
│   ├── status_router.py   # initial/next status, buy-intent skip
│   ├── prompt_builder.py  # pipeline + stage → (system_text, user_text)
│   ├── lead_resolver.py   # resolve or auto-create lead + contact
│   ├── reply_generator.py # history → prompt → Gemini → AIReply
│   └── message_processor.py # thin orchestrator
├── integrations/
│   ├── amocrm/
│   │   ├── client.py      # shared httpx client factories
│   │   ├── oauth.py       # OAuth token lifecycle (DB-backed)
│   │   ├── rest.py        # REST v4: leads, contacts, status
│   │   ├── chat.py        # X-Auth-Token Chat API v1 send (primary)
│   │   └── history.py     # two history sources + winner logger
│   ├── gemini/
│   │   └── client.py      # Gemini SDK wrapper + transient retry
│   └── anamarket/
│       └── api.py         # product lookup for Anamarket prompt
├── db/
│   ├── base.py            # declarative base + engine
│   ├── session.py         # async_session_maker
│   └── models.py          # AmoCRMToken
└── prompts/               # Gemini system prompts per pipeline
    ├── umari/
    ├── anamarket/
    └── rekruting/

old/                       # legacy code preserved for reference
├── app_legacy/
└── scripts_legacy/
```

## Prerequisites

- Python 3.12+
- PostgreSQL 14+
- amoCRM account on Расширенный plan or higher
- A Private Integration inside amoCRM (Settings → Integrations → Create Integration) — OAuth client_id + client_secret
- A public HTTPS URL pointing at port 2222 (ngrok, Cloudflare Tunnel, nginx…)
- A Google AI Studio API key (https://aistudio.google.com/apikey)

## Setup

```bash
# 1. Clone + venv
git clone <your-repo> chatbot_sales
cd chatbot_sales
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 2. PostgreSQL database
createdb -U postgres chatbot

# 3. Env file
cp .env.example .env
# Fill in every value (see "Environment variables" below)

# 4. Expose port 2222 publicly (dev)
ngrok http 2222
# copy the https URL into AMOCRM_REDIRECT_URI in .env

# 5. Bootstrap OAuth tokens (browser flow)
#    In amoCRM integration settings set Redirect URI to:
#      https://<your-public-host>/oauth/callback
#    Start the bot:
python app/main.py
#    Open amoCRM, click "Authorize" — tokens land in DB automatically.

# 6. Capture X-Auth-Token from a manager browser session
#    (see AMOJO_X_AUTH_TOKEN instructions in .env.example)
#    Paste into .env.

# 7. Add the webhook URL in amoCRM:
#    Settings → Integrations → your integration → Webhooks → Add
#    URL: https://<your-public-host>/webhook
#    Events: Chat message added

# 8. Restart the bot
python app/main.py
```

## Environment variables

Every variable is defined in `app/settings.py` via Pydantic `BaseSettings`. See `.env.example` for the canonical template with inline documentation. A quick reference:

| Variable | Required | Purpose |
|---|---|---|
| `AMOCRM_BASE_URL` | yes | Your amoCRM root URL (e.g. `https://yourname.amocrm.ru`) |
| `AMOCRM_SUBDOMAIN` | yes | The subdomain portion (`yourname`) |
| `AMOCRM_CLIENT_ID` | yes | Private Integration client ID (UUID) |
| `AMOCRM_CLIENT_SECRET` | yes | Private Integration client secret |
| `AMOCRM_REDIRECT_URI` | yes | OAuth redirect URI (usually `{public_host}/oauth/callback`) |
| `AMOJO_SCOPE_ID` | yes | Your amoCRM amojo account UUID — first UUID in the chat URL |
| `AMOJO_X_AUTH_TOKEN` | yes | Manager browser session token (see `.env.example` for capture steps) |
| `AMOJO_ORIGIN` | no | `Origin` header (your amoCRM root URL) |
| `AMOJO_REFERER` | no | `Referer` header (your amoCRM root URL + `/`) |
| `AMOJO_USER_AGENT` | no | `User-Agent` header (defaults to recent Chrome UA) |
| `AMOJO_PERSONA_NAME` | no | Display name shown in chat (default: `AI Bot`) |
| `AMOJO_PERSONA_AVATAR` | no | Avatar URL shown in chat |
| `AMOJO_V2_SCOPE_ID` | no | Optional — enables v2 custom-origin history source |
| `AMOJO_V2_SECRET` | no | Optional — HMAC secret for v2 history source |
| `GEMINI_API_KEY` | yes | Google AI Studio API key |
| `GEMINI_MODEL` | no | Model name (default `gemini-3-flash-preview`) |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASS` | yes | PostgreSQL connection |
| `LOG_LEVEL` | no | Root logger level (default `INFO`) |
| `HTTP_HOST` / `HTTP_PORT` | no | uvicorn bind (defaults: `0.0.0.0:2222`) |

## Running

```bash
# Dev
source venv/bin/activate
PYTHONPATH=. python -m uvicorn app.main:app --host 0.0.0.0 --port 2222 --reload

# Prod (plain python)
source venv/bin/activate
python app/main.py
```

Health check:
```bash
curl http://localhost:2222/
# {"status":"ok","service":"chatbot-sales","version":"0.2.0","db":"ok"}
```

Token inspection:
```bash
curl http://localhost:2222/tokens
curl -X POST http://localhost:2222/tokens/refresh
```

## Edge cases and special behaviors

These are documented here so nobody "helpfully" tries to fix them later.

1. **Buy-intent skip (UmarAI)** — if a lead is in the `sotib_olmoqchi` status (`83356002`), the bot **stops replying**. It exits before even calling Gemini. Rationale: once a customer expresses purchase intent, a human manager takes over and we don't want the bot to interject.
2. **UmarAI stage-based prompts** — for the UmarAI pipeline the Gemini prompt is assembled from `prompts/umari/stage_prompt.py` with stage-specific rules, and the LLM is **required** to return strict JSON: `{"answer": "...", "change_to_status_id": "..."}`. Other pipelines return plain text.
3. **Unsorted lead auto-creation** — if the webhook has no `lead_id` (message came from an unknown contact), the bot searches for an existing contact by `sender_id`, creates one if not found, and then creates a new lead in the **UmarAI pipeline by default** with the initial status `Yangi mijoz (AI)` (`83355998`).
4. **External-author filter** — the bot replies only when `author_type` is one of `external`, `contact`, `client`, `customer`. Manager / system / bot authors are silently ignored. This prevents reply loops.
5. **Scoped webhook route** — `POST /webhook/{scope_id}` exists because some chat connectors append the channel scope to the URL. Both routes behave identically.
6. **Form-data AND JSON webhook support** — amoCRM sends form-encoded nested keys like `message[add][0][text]`; the parser handles that and also accepts JSON bodies as a fallback.
7. **Chat origin mismatch (352)** — the reason we can't use Chat API v2 custom-origin for replies is documented in the "Why this architecture" section. Attempting to post back through `/v2/origin/custom/{scope_id}` into a native-channel chat returns `400 / error_sub_code 352`. Hard dead end; never going back to that path.
8. **X-Auth-Token expiration** — the browser session token lives roughly **3–7 days**. When it expires the send starts returning `401`. Renewal is currently manual:
   - Open amoCRM in Chrome as the manager persona
   - Send any chat message
   - DevTools → Network → pick the POST → copy the `x-auth-token` header
   - Paste into `.env` → restart the bot
   Auto-renew (Playwright headless login) is a TODO.
9. **Gemini transient errors** — responses with `503 UNAVAILABLE`, `429 RESOURCE_EXHAUSTED`, `overloaded`, or `high demand` trigger exponential backoff retry (2s → 4s → 8s, up to 4 attempts total). Permanent errors (auth, quota=0, model-not-found) fail fast and log the error.
10. **Gemini quota exhaustion** — if your API key has no free-tier quota for the selected model, you'll see `limit: 0` in the 429 body. Fix: switch `GEMINI_MODEL` or enable billing on the key.
11. **JSON apostrophe bug** — Gemini sometimes escapes Uzbek apostrophes as `\'` which is invalid JSON (`ma'qul` → `ma\'qul`). `core/json_normalize.py` rewrites `\'` → `'` before parsing.
12. **OAuth refresh-token revoked (401)** — if amoCRM returns 400/401 on a refresh attempt, the bot logs `amocrm.oauth.refresh_token_invalid`, deletes the stored token row, and bails. Recovery: visit `{public_host}/oauth/callback?code=...` from a fresh amoCRM authorize flow.
13. **Persona** — bot messages appear in the amoCRM chat timeline under `AMOJO_PERSONA_NAME` / `AMOJO_PERSONA_AVATAR`. Change these env vars to give the bot a dedicated identity (e.g. create a real "AI Bot" amoCRM user and use its name/avatar).
14. **Single-worker requirement** — the OAuth-token cache and any module-level state assume exactly one process. **Do not** run multiple uvicorn workers.
15. **No dedup** — intentionally removed. If amoCRM sends the same webhook twice (rare, but happens on their retry logic), the bot will reply twice. Add dedup back if this becomes a problem.
16. **Chat history — two sources logged** — both the `/ajax/v3/leads/{id}/events_timeline` endpoint and the amojo v2 custom-origin history endpoint are called in parallel. The richer one wins. Every call logs `history.compare timeline_n=X amojo_n=Y chosen=...` so you can empirically decide whether to keep both or drop the loser.

## Troubleshooting

**Send returns 401:** X-Auth-Token expired. Recapture (see edge case #8).

**Send returns 352 "chat origin mismatch":** you somehow ended up on the v2 custom-origin path. This file shouldn't exist in the new codebase — check you're on the `cleanup-refactor` branch or later.

**Webhook arrives but bot stays silent:** check the log for:
- `webhook.skipped reason=internal_author` → `author_type` is not external; the bot is doing the right thing.
- `processor.skipped_buy_intent` → lead is in `sotib_olmoqchi`; bot is intentionally silent.
- `processor.empty_answer skipping send` → Gemini returned empty or JSON parse failed.
- `processor.gemini_failed` → Gemini threw after all retries; check transient vs permanent in the traceback.

**Startup fails on import:** `PYTHONPATH=. python -c "from app.main import app"` — any missing env var will fail here with a Pydantic `ValidationError` telling you exactly what's missing.

## TODO

- **X-Auth-Token auto-renew** via Playwright headless login + cookie capture
- **Dedicated "AI Bot" amoCRM user** + matching persona
- **Rekruting pipeline prompts** under `app/prompts/rekruting/` (currently a minimal inline stub)
- **Systemd unit file** for production auto-restart
- **Empirical decision** on which chat history source to keep (timeline vs amojo v2)
- Optional: persistent dedup table if duplicate webhooks become a real issue

## License

Private project. No license granted.
