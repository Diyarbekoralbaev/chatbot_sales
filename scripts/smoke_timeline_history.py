"""Smoke test: fetch lead chat history from amoCRM UI timeline endpoint.

Usage:
  python scripts/smoke_timeline_history.py <lead_id>

This uses OAuth access token from DB.

Expected:
- Prints last ~20 chat messages (items type 89/90) as role/text pairs.
"""

import asyncio
import json
import sys
from pathlib import Path

# Allow running as: python scripts/smoke_timeline_history.py ...
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx

from app.db.db import async_session_maker
from app.functions.amocrm_oauth import get_valid_access_token
from app.services.amo_timeline import fetch_lead_chat_history_from_timeline


async def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2

    lead_id = sys.argv[1]

    async with async_session_maker() as session:
        access_token = await get_valid_access_token(session)

    async with httpx.AsyncClient(timeout=20) as client:
        hist = await fetch_lead_chat_history_from_timeline(
            client=client,
            access_token=access_token,
            lead_id=str(lead_id),
            limit=20,
        )

    print(json.dumps(hist, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
