"""Connect an amojo v2 custom origin channel to an amoCRM account.

Implements:
  POST https://amojo.amocrm.ru/v2/origin/custom/{channel_id}/connect

This call is required after installing/enabling the integration in the account.
After a successful connect, amojo returns a *scope_id* that must be used in:
  /v2/origin/custom/{scope_id}

Required env vars:
- AMOJO_V2_CHANNEL_ID: channel.id returned by provider (NOT scope_id)
- AMOJO_V2_SECRET: secret_key for signing
- AMOJO_V2_ACCOUNT_ID: account_id in Chats API (uuid)

Optional env vars:
- AMOJO_V2_CONNECT_TITLE
- AMOJO_V2_HOOK_API_VERSION (v1|v2) default v2
- AMOJO_V2_IS_TIME_WINDOW_DISABLED (true|false) default true

Usage (PowerShell/cmd):
  python scripts\connect_custom_origin_channel.py

It prints the response body and (if present) the resulting scope_id.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure the project root is on sys.path so `import app...` works when running
# `python scripts/...`.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
import os
from typing import Any, Dict, Optional

import httpx
from app.services.amojo_custom_origin import build_signed_headers, _json_dumps_compact


AMOJO_BASE_URL = "https://amojo.amocrm.ru"


def _bool_env(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "y", "on"}


async def connect_channel(
    *,
    channel_id: str,
    secret: str,
    account_id: str,
    hook_api_version: str = "v2",
    title: Optional[str] = None,
    is_time_window_disabled: bool = True,
) -> Dict[str, Any]:
    path = f"/v2/origin/custom/{channel_id}/connect"
    url = f"{AMOJO_BASE_URL}{path}"

    body: Dict[str, Any] = {
        "account_id": account_id,
        "hook_api_version": hook_api_version,
        "is_time_window_disabled": bool(is_time_window_disabled),
    }
    if title:
        body["title"] = title

    body_bytes = _json_dumps_compact(body)
    headers = build_signed_headers(method="POST", path=path, body_bytes=body_bytes, secret=secret)

    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(url, headers=headers, content=body_bytes)

    data: Dict[str, Any] = {}
    try:
        data = r.json() if r.content else {}
    except Exception:
        data = {"raw": r.text}

    return {
        "ok": r.status_code == 200,
        "status": r.status_code,
        "data": data,
    }


async def main() -> None:
    channel_id = os.getenv("AMOJO_V2_CHANNEL_ID")
    secret = os.getenv("AMOJO_V2_SECRET")
    account_id = os.getenv("AMOJO_V2_ACCOUNT_ID")

    if not channel_id or not secret or not account_id:
        raise SystemExit(
            "Missing env vars. Need AMOJO_V2_CHANNEL_ID, AMOJO_V2_SECRET, AMOJO_V2_ACCOUNT_ID"
        )

    title = os.getenv("AMOJO_V2_CONNECT_TITLE")
    hook_api_version = os.getenv("AMOJO_V2_HOOK_API_VERSION", "v2")
    is_time_window_disabled = _bool_env("AMOJO_V2_IS_TIME_WINDOW_DISABLED", True)

    result = await connect_channel(
        channel_id=channel_id,
        secret=secret,
        account_id=account_id,
        hook_api_version=hook_api_version,
        title=title,
        is_time_window_disabled=is_time_window_disabled,
    )

    print(json.dumps(result, ensure_ascii=False, indent=2))

    # Try to extract scope_id from common response shapes
    data = result.get("data") or {}
    scope_id = (
        data.get("scope_id")
        or (data.get("result") or {}).get("scope_id")
        or ((data.get("result") or {}).get("ru") or {}).get("scope_id")
    )
    if scope_id:
        print("\nSCOPE_ID:", scope_id)


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
