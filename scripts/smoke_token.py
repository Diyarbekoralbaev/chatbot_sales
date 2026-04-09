import asyncio
import os
import sys

# Ensure repo root is on sys.path so `import app.*` works when running as a script.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from app.db.db import async_session_maker
from app.functions.amocrm_oauth import get_valid_access_token


async def main() -> None:
    async with async_session_maker() as session:
        token = await get_valid_access_token(session)
        print("OK: got access token length:", len(token) if token else None)


if __name__ == "__main__":
    asyncio.run(main())
