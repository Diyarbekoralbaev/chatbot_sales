"""Smoke test: fetch amojo v2 custom origin chat history.

Usage:
  python scripts/smoke_custom_origin_history.py <conversation_id>

Env required:
  AMOJO_V2_SCOPE_ID
  AMOJO_V2_SECRET

Note:
- You said provider gave you endpoint:
    GET /v2/origin/custom/{scope_id}/chats/{conversation_id}/history
  This script signs the request.
"""

import asyncio
import json
import sys

from app.services.amojo_custom_origin import get_chat_history_via_custom_origin


async def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2

    conversation_id = sys.argv[1]
    data = await get_chat_history_via_custom_origin(conversation_id=conversation_id, limit=20)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

