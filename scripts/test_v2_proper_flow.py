#!/usr/bin/env python
"""
Test v2 API with proper flow:
1. Create chat via v2 API
2. Attach chat to contact via REST API
3. Send messages via v2 API

Based on working example from:
https://github.com/amocrm/amocrm-api-library/blob/master/examples/custom_origin/send_message.js
"""

import os
import sys
import asyncio
import json
import httpx
from datetime import datetime
from dotenv import load_dotenv

# Load .env
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

sys.path.insert(0, os.path.dirname(__file__) + "/..")

from app.services.amojo_v2_send import _build_signed_headers

# Get config
SCOPE_ID = os.getenv("AMOJO_V2_SCOPE_ID")
SECRET = os.getenv("AMOJO_V2_SECRET")
BOT_REF_ID = os.getenv("AMOJO_V2_BOT_REF_ID")
ACCESS_TOKEN = os.getenv("AMOCRM_ACCESS_TOKEN") or os.getenv("AMOCRM_AUTH")
SUBDOMAIN = os.getenv("AMOCRM_SUBDOMAIN")

BASE_URL_V2 = "https://amojo.amocrm.ru"
BASE_URL_REST = f"https://{SUBDOMAIN}.amocrm.ru"

print("=" * 80)
print("Test v2 API - Proper Flow (Create Chat → Send Message)")
print("=" * 80)
print()

print("[CONFIG]")
print(f"  SCOPE_ID: {SCOPE_ID[:30]}..." if SCOPE_ID else "  SCOPE_ID: NOT SET")
print(f"  SECRET: {SECRET[:30]}..." if SECRET else "  SECRET: NOT SET")
print(f"  BOT_REF_ID: {BOT_REF_ID}" if BOT_REF_ID else "  BOT_REF_ID: NOT SET")
print(f"  SUBDOMAIN: {SUBDOMAIN}" if SUBDOMAIN else "  SUBDOMAIN: NOT SET")
print()

if not all([SCOPE_ID, SECRET, BOT_REF_ID, SUBDOMAIN]):
    print("❌ Missing required env variables!")
    sys.exit(1)


async def step1_create_chat():
    """Step 1: Create chat via v2 API."""
    print()
    print("[STEP 1] Create Chat via v2 API")
    print("-" * 80)

    # Generate unique conversation_id
    from time import time
    conversation_id = f"test-conv-{int(time())}"

    payload = {
        "conversation_id": conversation_id,
        "user": {
            "ref_id": BOT_REF_ID  # Bot reference ID
        }
    }

    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{SCOPE_ID}/chats"
    url = f"{BASE_URL_V2}{path}"
    headers = _build_signed_headers("POST", path, body, SECRET)

    print(f"  URL: {url}")
    print(f"  Payload: {json.dumps(payload, indent=2)}")
    print()
    print("  Sending...")

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, content=body, headers=headers)

        print(f"  Status: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            chat_id = result.get("id")
            print(f"  ✅ Chat created!")
            print(f"  Chat ID: {chat_id}")
            print(f"  Response: {json.dumps(result, indent=2)}")
            return chat_id, conversation_id
        else:
            print(f"  ❌ Failed!")
            print(f"  Response: {response.text}")
            return None, None
    except Exception as e:
        print(f"  ❌ Exception: {e}")
        return None, None


async def step2_attach_chat_to_contact(chat_id, contact_id):
    """Step 2: Attach chat to contact via REST API."""
    print()
    print("[STEP 2] Attach Chat to Contact via REST API")
    print("-" * 80)

    payload = [
        {
            "contact_id": contact_id,
            "chat_id": chat_id
        }
    ]

    url = f"{BASE_URL_REST}/api/v4/contacts/chats"
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }

    print(f"  URL: {url}")
    print(f"  Contact ID: {contact_id}")
    print(f"  Chat ID: {chat_id}")
    print(f"  Payload: {json.dumps(payload, indent=2)}")
    print()
    print("  Sending...")

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, json=payload, headers=headers)

        print(f"  Status: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            print(f"  ✅ Chat attached!")
            print(f"  Response: {json.dumps(result, indent=2)}")
            return True
        else:
            print(f"  ❌ Failed!")
            print(f"  Response: {response.text}")
            return False
    except Exception as e:
        print(f"  ❌ Exception: {e}")
        return False


async def step3_send_message(conversation_id, contact_id, chat_id):
    """Step 3: Send message via v2 API."""
    print()
    print("[STEP 3] Send Message via v2 API")
    print("-" * 80)

    # Message from bot to contact
    payload = {
        "event_type": "new_message",
        "payload": {
            "timestamp": int(datetime.now().timestamp()),
            "msec_timestamp": int(datetime.now().timestamp() * 1000),
            "msgid": f"msg-{int(datetime.now().timestamp() * 1000)}",
            "conversation_id": conversation_id,
            "conversation_ref_id": chat_id,  # Link to the chat we created
            "sender": {
                "id": BOT_REF_ID,
                "ref_id": BOT_REF_ID,
                "name": "UmarAI Bot"
            },
            "receiver": {
                "id": str(contact_id),
                "name": "Test Contact"
            },
            "message": {
                "type": "text",
                "text": f"✅ Test message via v2 API! Sent at {datetime.now().strftime('%H:%M:%S')}"
            },
            "silent": False
        }
    }

    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{SCOPE_ID}"
    url = f"{BASE_URL_V2}{path}"
    headers = _build_signed_headers("POST", path, body, SECRET)

    print(f"  URL: {url}")
    print(f"  Conversation ID: {conversation_id}")
    print(f"  Chat ID: {chat_id}")
    print(f"  Contact ID: {contact_id}")
    print(f"  Message: {payload['payload']['message']['text']}")
    print()
    print("  Sending...")

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, content=body, headers=headers)

        print(f"  Status: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            print(f"  ✅ Message sent!")
            print(f"  Response: {json.dumps(result, indent=2)}")
            return True
        else:
            print(f"  ❌ Failed!")
            print(f"  Response: {response.text}")
            return False
    except Exception as e:
        print(f"  ❌ Exception: {e}")
        return False


async def main():
    """Main test flow."""

    # Get contact ID from user (optional for this test)
    print()
    print("[INFO] Testing v2 API direct chat creation and messaging")
    print()

    contact_id_input = input("Enter Contact ID (or press Enter to skip): ").strip()

    if contact_id_input:
        try:
            contact_id = int(contact_id_input)
        except ValueError:
            print("❌ Invalid contact ID!")
            sys.exit(1)
    else:
        contact_id = None
        print("  Skipping contact attachment (optional)")

    print()

    # Step 1: Create chat
    chat_id, conversation_id = await step1_create_chat()
    if not chat_id:
        print()
        print("❌ Failed to create chat!")
        sys.exit(1)

    # Step 2: Attach chat to contact (if provided)
    if contact_id:
        attached = await step2_attach_chat_to_contact(chat_id, contact_id)
        if not attached:
            print()
            print("⚠️  Failed to attach chat (continuing anyway)")

    # Step 3: Send message
    sent = await step3_send_message(conversation_id, contact_id or "test-user", chat_id)
    if not sent:
        print()
        print("❌ Failed to send message!")
        sys.exit(1)

    # Summary
    print()
    print("=" * 80)
    print("✅ SUCCESS! CHAT CREATED AND MESSAGE SENT!")
    print("=" * 80)
    print()
    print("What was done:")
    print(f"  1. Created chat: {chat_id}")
    if contact_id:
        print(f"  2. Attached to contact: {contact_id}")
    print(f"  3. Sent message")
    print()
    print("Now check AmoCRM UI:")
    if contact_id:
        print(f"  1. Open contact #{contact_id}")
    print(f"  2. Go to Chats section")
    print(f"  3. You should see a new chat with the message!")
    print()
    print("If message appears → v2 API is working! 🎉")
    print()


if __name__ == "__main__":
    asyncio.run(main())

