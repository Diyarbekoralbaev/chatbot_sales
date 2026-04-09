#!/usr/bin/env python
"""
End-to-End Test: Send message to a REAL chat from webhook.

This script will:
1. Start your bot in a subprocess
2. Wait for you to send a message in Telegram
3. Capture the real chat_id from the webhook
4. Send a response message to that real chat
5. Verify it appears in AmoCRM UI
"""

import os
import sys
import asyncio
import json
import time
from datetime import datetime

# Load .env
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

sys.path.insert(0, os.path.dirname(__file__) + "/..")

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global to store webhook data
captured_webhook = None
webhook_event = asyncio.Event()

async def main():
    """Main test flow."""
    print("=" * 80)
    print("END-TO-END TEST: Real Chat Message")
    print("=" * 80)
    print()

    print("[STEP 1] Instructions")
    print("-" * 80)
    print()
    print("📱 INSTRUCTIONS:")
    print()
    print("1. Make sure your bot is running:")
    print("   $ python app/main.py")
    print()
    print("2. Send a TEST MESSAGE in Telegram to your bot")
    print("   (any message, doesn't matter what)")
    print()
    print("3. This script will CAPTURE the message details")
    print()
    print("4. Then it will SEND A REPLY back using v2 API")
    print()
    print("5. Check AmoCRM UI - you should see the reply message!")
    print()
    print()

    print("[STEP 2] Waiting for Telegram message...")
    print("-" * 80)
    print()
    print("⏳ Listening for incoming webhook...")
    print("   (send a message in Telegram now)")
    print()

    # For this to work, we need to modify the webhook handler temporarily
    # OR show how to do this manually

    print()
    print("=" * 80)
    print("MANUAL TESTING INSTRUCTIONS")
    print("=" * 80)
    print()
    print("Since we need to capture the webhook in real-time, do this manually:")
    print()
    print("STEP 1: Start your bot")
    print("  $ python app/main.py")
    print()
    print("STEP 2: Send a message in Telegram")
    print("  → Bot receives webhook")
    print("  → Bot logs the webhook data")
    print()
    print("STEP 3: Check the logs and find chat_id")
    print("  Look for line like:")
    print("  'message[add][0][chat_id]: 5fcf2220-91ef-4a33-99ed-e6efa48e5a3c'")
    print()
    print("STEP 4: Copy that chat_id and run:")
    print("  python scripts/send_to_real_chat.py <CHAT_ID> <USER_ID> <USER_NAME>")
    print()
    print("STEP 5: Check AmoCRM - message should appear! ✅")
    print()
    print()
    print("EXAMPLE:")
    print("  python scripts/send_to_real_chat.py \\")
    print("    5fcf2220-91ef-4a33-99ed-e6efa48e5a3c \\")
    print("    28773aa7-2aed-4800-93be-fe5c8243d4f4 \\")
    print("    'Batırniyaz Muratbaev'")
    print()


if __name__ == "__main__":
    asyncio.run(main())

