"""Dump amoCRM pipelines and their statuses (stages).

This script:
- Loads a valid amoCRM access token from DB (using existing OAuth manager).
- Calls GET /api/v4/leads/pipelines
- Prints pipeline + status IDs/names.
- Saves the full JSON response to a file for inspection.

Usage (Windows):
    python scripts\dump_pipelines_statuses.py

Env:
- AMOCRM_BASE_URL must be set (e.g. https://{subdomain}.amocrm.ru)
- DB_* settings must be set so the token can be read.
"""

import asyncio
import json
import os
import sys
from datetime import datetime

import httpx

# Ensure repo root is on sys.path so `import app.*` works when running as a script.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from app.config import AMOCRM_BASE_URL  # noqa: E402
from app.db.db import async_session_maker  # noqa: E402
from app.functions.amocrm_oauth import get_valid_access_token  # noqa: E402


def _headers(access_token: str) -> dict:
    return {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }


async def fetch_pipelines(access_token: str) -> dict:
    url = f"{AMOCRM_BASE_URL.rstrip('/')}/api/v4/leads/pipelines"
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(url, headers=_headers(access_token))
        r.raise_for_status()
        return r.json()


def print_summary(data: dict) -> None:
    embedded = data.get("_embedded") or {}
    pipelines = embedded.get("pipelines") or []

    print(f"Found pipelines: {len(pipelines)}")

    for p in pipelines:
        pid = p.get("id")
        pname = p.get("name")
        print("\n" + "=" * 80)
        print(f"Pipeline: {pname} (id={pid})")

        statuses = (p.get("_embedded") or {}).get("statuses") or []
        print(f"Statuses: {len(statuses)}")
        for s in statuses:
            sid = s.get("id")
            sname = s.get("name")
            is_final = s.get("is_final")
            print(f"  - {sname} (id={sid}, is_final={is_final})")


def save_json(data: dict) -> str:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(REPO_ROOT, "scripts", "out")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"pipelines_{ts}.json")

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    return out_path


async def main() -> None:
    if not AMOCRM_BASE_URL:
        raise RuntimeError("AMOCRM_BASE_URL is not set.")

    async with async_session_maker() as session:
        access_token = await get_valid_access_token(session)

    data = await fetch_pipelines(access_token)
    print_summary(data)
    out_path = save_json(data)
    print("\nSaved full response to:")
    print(out_path)


if __name__ == "__main__":
    asyncio.run(main())

