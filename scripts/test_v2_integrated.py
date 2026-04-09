#!/usr/bin/env python
"""
Test script for integrated v2 message sending from webhook flow.

Simulates: webhook received → AI reply generated → message sent via v2 API
"""

import asyncio
import os
import sys
import json
from datetime import datetime

# Load .env FIRST before any other imports
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__) + "/..")


from app.services.amojo_v2_send import send_message_reply

async def test_v2_message_send():
    """Test sending a message via v2 API."""
    print("=" * 80)
    print("Testing v2 Message Send (Integrated)")
    print("=" * 80)
    print()

    # Test data (from your recent webhook)
    conversation_id = "5fcf2220-91ef-4a33-99ed-e6efa48e5a3c"  # chat_id
    client_id = "28773aa7-2aed-4800-93be-fe5c8243d4f4"  # author.id
    client_name = "Batırniyaz Muratbaev"
    message_text = "✅ Привет! Это сообщение отправлено через интегрированный v2 API (send_message_reply wrapper)."

    print("[TEST DATA]")
    print(f"  conversation_id: {conversation_id}")
    print(f"  client_id: {client_id}")
    print(f"  client_name: {client_name}")
    print(f"  message: {message_text}")
    print()

    print("[SENDING MESSAGE VIA send_message_reply()]...")
    result = await send_message_reply(
        conversation_id=conversation_id,
        client_id=client_id,
        client_name=client_name,
        message_text=message_text,
        silent=False,
    )

    print()
    if result:
        print("✅ SUCCESS!")
        print(f"Response: {json.dumps(result, indent=2)}")
        return True
    else:
        print("❌ FAILED!")
        print("Check logs for details.")
        return False


async def main():
    success = await test_v2_message_send()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())

