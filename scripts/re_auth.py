"""Simple re-auth helper for amoCRM OAuth.

Usage (Windows cmd.exe):
  python scripts\re_auth.py <authorization_code>

If you don't have the authorization code yet, open the authorization URL in browser:
  {AMOCRM_BASE_URL.rstrip('/')}/oauth?client_id={AMOCRM_CLIENT_ID}&redirect_uri={AMOCRM_REDIRECT_URI}&response_type=code&state=manual_reauth

The script will call the exchange endpoint via the app code and store tokens in DB.
"""
import asyncio
import sys

from app.db.db import async_session_maker
from app.functions.amocrm_oauth import exchange_auth_code

async def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts\\re_auth.py <authorization_code>")
        return

    code = sys.argv[1]
    async with async_session_maker() as session:
        try:
            token = await exchange_auth_code(session, code=code)
            print("Successfully exchanged code and stored token:")
            print(f"  access_token: {token.access_token[:8]}... (len={len(token.access_token)})")
            print(f"  refresh_token: {token.refresh_token[:8]}... (len={len(token.refresh_token)})")
            print(f"  expires_at: {token.expires_at}")
        except Exception as e:
            print("Failed to exchange authorization code:")
            print(e)

if __name__ == '__main__':
    asyncio.run(main())
