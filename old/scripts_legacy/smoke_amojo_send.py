"""Smoke test for amojo v1 send.

Usage (PowerShell/cmd):
  python scripts/smoke_amojo_send.py <chat_id> <talk_id> <contact_id> <lead_id> <recipient_uuid> "text" [crm_account_id]

Env helpers (recommended if amojo returns 401 with OAuth Bearer):
  AMOJO_X_AUTH_TOKEN=<value from browser request header x-auth-token>
  AMOJO_ORIGIN=https://<your_subdomain>.amocrm.ru
  AMOJO_REFERER=https://<your_subdomain>.amocrm.ru/

This uses the access token stored in DB (via app.functions.amocrm_oauth).

Note:
- If amojo returns 401 even after refresh, your account likely requires X-Auth-Token
  (browser session token) instead of OAuth Bearer.
"""

import asyncio
import os
import sys

from app.db.db import async_session_maker
from app.functions.amocrm_oauth import get_valid_access_token
from app.services.amo_chat import send_amojo_message


async def main() -> int:
    if len(sys.argv) < 7:
        print(__doc__)
        return 2

    chat_id = sys.argv[1]
    talk_id = int(sys.argv[2])
    contact_id = int(sys.argv[3])
    lead_id = int(sys.argv[4])
    recipient_id = sys.argv[5]
    text = sys.argv[6]
    crm_account_id = int(sys.argv[7]) if len(sys.argv) >= 8 else int(os.getenv("AMOCRM_ACCOUNT_ID", "32868766"))

    async with async_session_maker() as session:
        token = await get_valid_access_token(session)

    ok = await send_amojo_message(
        access_token=token,
        chat_id=chat_id,
        lead_id=lead_id,
        recipient_id=recipient_id,
        crm_dialog_id=talk_id,
        crm_contact_id=contact_id,
        crm_account_id=crm_account_id,
        text=text,
        silent=False,
    )

    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
