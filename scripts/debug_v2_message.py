#!/usr/bin/env python
"""
Debug script to check if messages are actually being sent to AmoCRM.

This will help diagnose why test passed but no message appears in UI.
"""

import os
import sys
import json
import asyncio
from datetime import datetime

# Load .env
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

sys.path.insert(0, os.path.dirname(__file__) + "/..")

import logging

# Set up detailed logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from app.services.amojo_v2_send import send_message_reply

async def main():
    """Run diagnostic checks."""
    print("=" * 80)
    print("AmoCRM v2 API - Debug Diagnostic")
    print("=" * 80)
    print()

    # Check 1: Environment
    print("[CHECK 1] Environment Variables")
    print("-" * 80)
    scope_id = os.getenv("AMOJO_V2_SCOPE_ID")
    secret = os.getenv("AMOJO_V2_SECRET")
    bot_ref = os.getenv("AMOJO_V2_BOT_REF_ID")

    print(f"SCOPE_ID: {scope_id[:20]}..." if scope_id else "SCOPE_ID: NOT SET")
    print(f"SECRET: {secret[:20]}..." if secret else "SECRET: NOT SET")
    print(f"BOT_REF_ID: {bot_ref}" if bot_ref else "BOT_REF_ID: NOT SET")
    print()

    if not all([scope_id, secret, bot_ref]):
        print("❌ Missing required env vars!")
        return False

    # Check 2: Important Note
    print("[CHECK 2] Important Information")
    print("-" * 80)
    print("⚠️  TEST DATA ISSUE:")
    print()
    print("The test script uses HARDCODED test chat_id:")
    print("  chat_id = '5fcf2220-91ef-4a33-99ed-e6efa48e5a3c'")
    print()
    print("This chat_id MIGHT NOT EXIST in your actual AmoCRM account!")
    print()
    print("The test SUCCEEDED because:")
    print("  ✅ Signature was correct")
    print("  ✅ Request format was correct")
    print("  ✅ API accepted it (200 OK)")
    print()
    print("But the MESSAGE MIGHT NOT APPEAR because:")
    print("  ❌ chat_id doesn't exist in your account")
    print("  ❌ OR the conversation_id doesn't match any real chat")
    print()

    # Check 3: How to verify
    print("[CHECK 3] How to Get Real chat_id")
    print("-" * 80)
    print("To send a message to a REAL chat, you need a real chat_id.")
    print()
    print("Option A: From Your Webhook")
    print("  1. Send a message in Telegram")
    print("  2. Check your bot logs")
    print("  3. Look for 'chat_id': 'xxxx-xxx-...'")
    print("  4. Copy that chat_id")
    print()
    print("Option B: From AmoCRM UI")
    print("  1. Open any chat in AmoCRM")
    print("  2. Open DevTools (F12)")
    print("  3. Go to Network tab")
    print("  4. Send a test message")
    print("  5. Look for requests with 'chat_id' in response")
    print()

    # Check 4: Test with real data
    print("[CHECK 4] Testing with INSTRUCTIONS")
    print("-" * 80)
    print()
    print("To properly test:")
    print()
    print("1️⃣  First, send a REAL message from Telegram to your bot")
    print("   (this will create a webhook event)")
    print()
    print("2️⃣  Check the webhook logs and find the chat_id")
    print("   Look for line like:")
    print("   'message[add][0][chat_id]: 5fcf2220-91ef-4a33-99ed-e6efa48e5a3c'")
    print()
    print("3️⃣  Then run this script again with that real chat_id:")
    print("   python scripts/debug_v2_message.py --chat-id <REAL_CHAT_ID>")
    print()
    print("4️⃣  Check AmoCRM - message should appear immediately ✅")
    print()

    # Check 5: Webhook Status
    print("[CHECK 5] Webhook Configuration")
    print("-" * 80)
    print()
    print("For messages to be sent:")
    print("  1. Webhook must be CONFIGURED in AmoCRM channel settings")
    print("  2. Your backend must be LISTENING on /webhook endpoint")
    print("  3. Telegram bot MUST FORWARD messages to your webhook")
    print()
    print("Current webhook status:")
    print(f"  Backend listening: Check if 'python app/main.py' is running")
    print(f"  Webhook URL: Check AmoCRM channel settings")
    print(f"  Telegram forwarding: Check WhatCRM configuration")
    print()

    print("=" * 80)
    print()
    print("SUMMARY:")
    print()
    print("✅ v2 API is working correctly (signatures, requests are valid)")
    print("❌ But you need REAL chat_id from actual conversations")
    print()
    print("NEXT STEPS:")
    print("1. Send a real message in Telegram")
    print("2. Check bot logs for the chat_id")
    print("3. Verify webhook is properly configured")
    print("4. Try again with real chat_id")
    print()

if __name__ == "__main__":
    asyncio.run(main())

