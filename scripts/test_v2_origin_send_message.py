#!/usr/bin/env python
"""
Test script for AmoCRM Chat API v2 custom origin.
Tests: 1) Import chat, 2) Send message from bot
Uses: AMOJO_V2_SCOPE_ID, AMOJO_V2_SECRET, AMOJO_V2_BOT_REF_ID
"""

import os
import sys
import json
import hashlib
import hmac
from datetime import datetime
from email.utils import formatdate
from time import time
import asyncio

try:
    import httpx
except ImportError:
    print("httpx not found. Install: pip install httpx")
    sys.exit(1)

# Read .env manually (no dotenv dependency)
def load_env():
    env_path = os.path.join(os.path.dirname(__file__), '..', '.env')
    env = {}
    if os.path.exists(env_path):
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, val = line.split('=', 1)
                    env[key.strip()] = val.strip().strip('"').strip("'")
    return env

ENV = load_env()

# Required configs
SCOPE_ID = ENV.get('AMOJO_V2_SCOPE_ID')
SECRET = ENV.get('AMOJO_V2_SECRET')
BOT_REF_ID = ENV.get('AMOJO_V2_BOT_REF_ID')
ACCOUNT_ID = ENV.get('AMOJO_V2_ACCOUNT_ID')

print(f"[CONFIG]")
print(f"  SCOPE_ID: {SCOPE_ID}")
print(f"  SECRET: {SECRET[:20]}...")
print(f"  BOT_REF_ID: {BOT_REF_ID}")
print(f"  ACCOUNT_ID: {ACCOUNT_ID}")
print()

if not all([SCOPE_ID, SECRET, BOT_REF_ID, ACCOUNT_ID]):
    print("❌ Missing required env vars!")
    sys.exit(1)

BASE_URL = "https://amojo.amocrm.ru"


def build_signed_headers(method: str, path: str, body: bytes, secret: str) -> dict:
    """
    Build signed headers for AmoCRM Chat API v2.
    Returns: {Date, Content-Type, Content-MD5, X-Signature}
    """
    md5_hash = hashlib.md5(body).hexdigest().lower()
    date = formatdate(timeval=None, usegmt=True)
    content_type = "application/json"

    # String to sign
    str_to_sign = "\n".join([
        method.upper(),
        md5_hash,
        content_type,
        date,
        path,
    ])

    # HMAC-SHA1 signature
    signature = hmac.new(
        secret.encode(),
        str_to_sign.encode(),
        hashlib.sha1
    ).hexdigest().lower()

    print(f"[SIGNATURE DEBUG]")
    print(f"  Method: {method.upper()}")
    print(f"  MD5: {md5_hash}")
    print(f"  Content-Type: {content_type}")
    print(f"  Date: {date}")
    print(f"  Path: {path}")
    print(f"  String to sign:\n{repr(str_to_sign)}")
    print(f"  Signature: {signature}")
    print()

    return {
        "Date": date,
        "Content-Type": content_type,
        "Content-MD5": md5_hash,
        "X-Signature": signature,
    }


async def import_chat(client: httpx.AsyncClient, conversation_id: str, sender_id: str, sender_name: str, receiver_id: str, receiver_name: str):
    """
    Step 1: Import/Create chat in API чатов
    """
    print("[STEP 1] Importing chat into API чатов...")

    payload = {
        "event_type": "new_message",
        "payload": {
            "timestamp": int(time()),
            "msec_timestamp": int(time() * 1000),
            "msgid": f"import-{int(time())}",
            "conversation_id": conversation_id,
            "sender": {
                "id": sender_id,
                "name": sender_name,
                "ref_id": BOT_REF_ID,
            },
            "receiver": {
                "id": receiver_id,
                "name": receiver_name,
            },
            "message": {
                "type": "text",
                "text": "[System] Chat imported from custom origin",
            },
            "silent": True,  # Don't create notification
        },
    }

    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{SCOPE_ID}"
    headers = build_signed_headers("POST", path, body, SECRET)

    url = BASE_URL + path
    print(f"  POST {url}")
    print(f"  Headers: {headers}")
    print(f"  Body: {json.dumps(payload, indent=2, ensure_ascii=False)}\n")

    try:
        response = await client.post(url, content=body, headers=headers)
        print(f"  Status: {response.status_code}")
        print(f"  Response: {response.text}\n")

        if response.status_code == 200:
            result = response.json()
            print(f"  ✅ Chat imported successfully!")
            print(f"  Response: {json.dumps(result, indent=2)}\n")
            return result
        else:
            print(f"  ❌ Failed to import chat!")
            return None
    except Exception as e:
        print(f"  ❌ Exception: {e}\n")
        return None


async def send_message(client: httpx.AsyncClient, conversation_id: str, sender_id: str, sender_name: str, receiver_id: str, receiver_name: str, message_text: str):
    """
    Step 2: Send message from bot to client
    """
    print("[STEP 2] Sending message from bot...")

    payload = {
        "event_type": "new_message",
        "payload": {
            "timestamp": int(time()),
            "msec_timestamp": int(time() * 1000),
            "msgid": f"msg-{int(time())}",
            "conversation_id": conversation_id,
            "sender": {
                "id": sender_id,
                "name": sender_name,
                "ref_id": BOT_REF_ID,
            },
            "receiver": {
                "id": receiver_id,
                "name": receiver_name,
            },
            "message": {
                "type": "text",
                "text": message_text,
            },
            "silent": False,
        },
    }

    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    path = f"/v2/origin/custom/{SCOPE_ID}"
    headers = build_signed_headers("POST", path, body, SECRET)

    url = BASE_URL + path
    print(f"  POST {url}")
    print(f"  Body: {json.dumps(payload, indent=2, ensure_ascii=False)}\n")

    try:
        response = await client.post(url, content=body, headers=headers)
        print(f"  Status: {response.status_code}")
        print(f"  Response: {response.text}\n")

        if response.status_code == 200:
            result = response.json()
            print(f"  ✅ Message sent successfully!")
            print(f"  Response: {json.dumps(result, indent=2)}\n")
            return result
        else:
            print(f"  ❌ Failed to send message!")
            return None
    except Exception as e:
        print(f"  ❌ Exception: {e}\n")
        return None


async def main():
    """
    Main test sequence
    """
    print("=" * 80)
    print("AmoCRM Chat API v2 Custom Origin - Test Script")
    print("=" * 80)
    print()

    # Test data (from recent webhook)
    # Replace these with actual values from your webhook!
    conversation_id = "5fcf2220-91ef-4a33-99ed-e6efa48e5a3c"  # chat_id from webhook
    sender_id = "umarai-bot-001"  # your bot internal ID
    sender_name = "UmarAI Telegram"
    receiver_id = "28773aa7-2aed-4800-93be-fe5c8243d4f4"  # author.id from webhook
    receiver_name = "Batırniyaz Muratbaev"  # author.name from webhook
    message_text = "Привет! 👋 Я UmarAI бот. Как дела? 😊"

    print(f"[TEST DATA]")
    print(f"  conversation_id (chat_id): {conversation_id}")
    print(f"  sender_id (bot): {sender_id}")
    print(f"  receiver_id (client): {receiver_id}")
    print(f"  receiver_name: {receiver_name}")
    print()

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Step 1: Import chat
        import_result = await import_chat(
            client,
            conversation_id=conversation_id,
            sender_id=sender_id,
            sender_name=sender_name,
            receiver_id=receiver_id,
            receiver_name=receiver_name,
        )

        # Step 2: Send message
        send_result = await send_message(
            client,
            conversation_id=conversation_id,
            sender_id=sender_id,
            sender_name=sender_name,
            receiver_id=receiver_id,
            receiver_name=receiver_name,
            message_text=message_text,
        )

    print("=" * 80)
    print("Test completed!")
    print("=" * 80)
    print()
    print("📝 Next steps:")
    print("  1. Check AmoCRM UI for the message in the chat")
    print("  2. If 200 OK but no message in UI, check webhook.site or logs")
    print("  3. If 401, verify X-Signature calculation")
    print("  4. If 403, verify SECRET is correct")
    print()


if __name__ == "__main__":
    asyncio.run(main())

