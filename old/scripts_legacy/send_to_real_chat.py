#!/usr/bin/env python
"""
Send message to a REAL chat using captured webhook data.

Usage:
  python scripts/send_to_real_chat.py <chat_id> <user_id> <user_name> [message]

Example:
  python scripts/send_to_real_chat.py ^
    5fcf2220-91ef-4a33-99ed-e6efa48e5a3c ^
    28773aa7-2aed-4800-93be-fe5c8243d4f4 ^
    "Batırniyaz Muratbaev"

Or with custom message:
  python scripts/send_to_real_chat.py ^
    5fcf2220-91ef-4a33-99ed-e6efa48e5a3c ^
    28773aa7-2aed-4800-93be-fe5c8243d4f4 ^
    "Batırniyaz Muratbaev" ^
    "Custom message text"
"""

import os
import sys
import asyncio
from datetime import datetime

# Load .env
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

sys.path.insert(0, os.path.dirname(__file__) + "/..")

from app.services.amojo_v2_send import send_message_reply


async def send_test_message(chat_id, user_id, user_name, message=None):
    """Send a test message to a real chat."""

    print("=" * 80)
    print("Send Message to Real Chat")
    print("=" * 80)
    print()

    print("[DATA]")
    print(f"  chat_id (conversation_id): {chat_id}")
    print(f"  user_id (client_id):       {user_id}")
    print(f"  user_name:                 {user_name}")
    print()

    if not message:
        message = f"✅ Test message from v2 API! Sent at {datetime.now().strftime('%H:%M:%S')}"

    print("[MESSAGE]")
    print(f"  Text: {message}")
    print()

    print("[SENDING]")
    print("-" * 80)

    result = await send_message_reply(
        conversation_id=chat_id,
        client_id=user_id,
        client_name=user_name,
        message_text=message,
        silent=False,
    )

    print()
    print("[RESULT]")
    print("-" * 80)

    if result:
        print("✅ SUCCESS!")
        print()
        print("Message was sent to AmoCRM.")
        print()
        print("Check your AmoCRM UI:")
        print(f"  1. Open the chat (conversation_id: {chat_id[:20]}...)")
        print(f"  2. Look for message: '{message}'")
        print(f"  3. Sender: 'UmarAI Bot'")
        print("  4. It should appear instantly! ✅")
        print()

        if result.get('new_message'):
            msg = result['new_message']
            print("Response details:")
            print(f"  msgid: {msg.get('msgid')}")
            print(f"  ref_id: {msg.get('ref_id')}")
        print()
        return 0
    else:
        print("❌ FAILED!")
        print()
        print("Message was NOT sent. Check:")
        print("  1. chat_id is valid")
        print("  2. user_id is valid")
        print("  3. Env vars are set (AMOJO_V2_*)")
        print("  4. Check logs for error details")
        print()
        return 1


if __name__ == "__main__":
    # Handle running with simple arguments
    if len(sys.argv) < 4:
        print(__doc__)
        print("ERROR: Missing required arguments!")
        print()
        print("Usage:")
        print("  python scripts/send_to_real_chat.py <chat_id> <user_id> <user_name> [message]")
        print()
        print("Example (Windows):")
        print("  python scripts/send_to_real_chat.py ^")
        print("    5fcf2220-91ef-4a33-99ed-e6efa48e5a3c ^")
        print("    28773aa7-2aed-4800-93be-fe5c8243d4f4 ^")
        print('    "Batırniyaz Muratbaev"')
        print()
        print("Example (Linux/Mac):")
        print("  python scripts/send_to_real_chat.py \\")
        print("    5fcf2220-91ef-4a33-99ed-e6efa48e5a3c \\")
        print("    28773aa7-2aed-4800-93be-fe5c8243d4f4 \\")
        print('    "Batırniyaz Muratbaev"')
        sys.exit(1)

    chat_id = sys.argv[1]
    user_id = sys.argv[2]
    user_name = sys.argv[3]
    message = sys.argv[4] if len(sys.argv) > 4 else None

    exit_code = asyncio.run(send_test_message(chat_id, user_id, user_name, message))
    sys.exit(exit_code)

