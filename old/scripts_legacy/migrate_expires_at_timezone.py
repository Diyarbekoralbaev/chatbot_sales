"""One-off migration: make amocrm_token.expires_at timezone-aware.

This project doesn't appear to use Alembic yet, so this script applies a safe
DDL change directly.

What it does
- Ensures the column type is TIMESTAMP WITH TIME ZONE.
- Converts existing values assuming they were stored in Asia/Tashkent local time.

How to run (PowerShell or cmd)
    python scripts\migrate_expires_at_timezone.py

You can run it multiple times; it uses IF EXISTS and should be idempotent.
"""

import asyncio
import os
import sys

# Ensure repo root is on sys.path so `import app.*` works when running as a script.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from sqlalchemy import text

from app.db.db import engine


MIGRATION_SQL = """
ALTER TABLE IF EXISTS amocrm_token
    ALTER COLUMN expires_at TYPE TIMESTAMPTZ
    USING expires_at AT TIME ZONE 'Asia/Tashkent';
"""


async def main() -> None:
    async with engine.begin() as conn:
        await conn.execute(text(MIGRATION_SQL))


if __name__ == "__main__":
    asyncio.run(main())
