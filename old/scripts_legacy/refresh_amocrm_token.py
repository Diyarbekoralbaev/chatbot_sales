#!/usr/bin/env python
"""
Refresh AmoCRM access token.

Usage:
  python scripts/refresh_amocrm_token.py

This script:
1. Reads the refresh_token from database
2. Exchanges it for a new access_token
3. Stores new tokens in database
4. Updates .env file with new access_token (optional)
"""

import os
import sys
import asyncio
from pathlib import Path

# Load .env
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

sys.path.insert(0, os.path.dirname(__file__) + "/..")

from app.db.get_db import async_session_maker
from app.functions.amocrm_oauth import refresh_access_token


async def main():
    """Main function to refresh token."""

    print("=" * 80)
    print("AmoCRM Access Token Refresh")
    print("=" * 80)
    print()

    try:
        async with async_session_maker() as session:
            print("[STEP 1] Connecting to database...")
            print("  ✅ Connected")
            print()

            print("[STEP 2] Refreshing token...")
            token = await refresh_access_token(session)
            print("  ✅ Token refreshed!")
            print()

            print("[TOKEN DETAILS]")
            print(f"  Access Token: {token.access_token[:50]}...")
            print(f"  Refresh Token: {token.refresh_token[:50]}...")
            print(f"  Expires At: {token.expires_at}")
            print()

            print("[STEP 3] Updating .env file (optional)...")
            update_env = input("  Update .env with new access_token? (y/n): ").strip().lower()

            if update_env == 'y':
                _update_env_file(token.access_token)
                print("  ✅ .env updated!")
            else:
                print("  ⏭️  Skipping .env update")
            print()

            print("=" * 80)
            print("✅ SUCCESS! Token refreshed and stored in database")
            print("=" * 80)
            print()
            print("The new token will be used by:")
            print("  • Webhook handlers")
            print("  • API requests to AmoCRM")
            print("  • All services that need authentication")
            print()
            print("Token is valid until:", token.expires_at)
            print()

    except Exception as e:
        print()
        print("=" * 80)
        print("❌ ERROR!")
        print("=" * 80)
        print()
        print(f"Error: {e}")
        print()
        print("Troubleshooting:")
        print("  1. Make sure database is running")
        print("  2. Make sure you have a stored refresh_token in database")
        print("  3. Check your internet connection")
        print("  4. Check AmoCRM OAuth credentials in .env")
        print()
        return 1

    return 0


def _update_env_file(access_token: str) -> None:
    """Update .env file with new access_token."""
    env_path = Path(__file__).parent.parent / '.env'

    if not env_path.exists():
        print("  ⚠️  .env file not found!")
        return

    # Read current .env
    with open(env_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # Update or add AMOCRM_ACCESS_TOKEN
    updated = False
    for i, line in enumerate(lines):
        if line.startswith('AMOCRM_ACCESS_TOKEN='):
            lines[i] = f'AMOCRM_ACCESS_TOKEN={access_token}\n'
            updated = True
            break

    if not updated:
        # Add new line before database config
        for i, line in enumerate(lines):
            if line.startswith('DB_PASS='):
                lines.insert(i, f'AMOCRM_ACCESS_TOKEN={access_token}\n')
                lines.insert(i + 1, '\n')
                updated = True
                break

    if not updated:
        # Just append at end
        lines.append(f'\nAMOCRM_ACCESS_TOKEN={access_token}\n')

    # Write back
    with open(env_path, 'w', encoding='utf-8') as f:
        f.writelines(lines)


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

