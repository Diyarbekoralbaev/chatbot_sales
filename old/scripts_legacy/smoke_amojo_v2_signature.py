"""Smoke-test: build amojo v2 signature headers.

This doesn't make a network call. It's only to verify that:
- compact JSON body serialization is stable
- Content-MD5 matches the body
- X-Signature matches expected HMAC-SHA1

Usage:
  python scripts\smoke_amojo_v2_signature.py

Make sure you set in .env:
  AMOJO_V2_SECRET
  AMOJO_V2_SCOPE_ID

Optionally set:
  AMOJO_V2_BOT_REF_ID
"""

from __future__ import annotations

import os

from app.services.amojo_custom_origin import build_new_message_payload, build_signed_headers, _json_dumps_compact


def main() -> None:
    scope_id = os.getenv("AMOJO_V2_SCOPE_ID")
    secret = os.getenv("AMOJO_V2_SECRET")
    assert scope_id, "AMOJO_V2_SCOPE_ID is required"
    assert secret, "AMOJO_V2_SECRET is required"

    path = f"/v2/origin/custom/{scope_id}"

    payload = build_new_message_payload(
        conversation_id="conv-123",
        msgid="msg-123",
        text="hello",
        sender_id="my_int-bot",
        sender_name="Bot",
        receiver_id="client-1",
        receiver_name="Client",
        silent=True,
        timestamp=1700000000,
    )

    body = _json_dumps_compact(payload)

    headers = build_signed_headers(method="POST", path=path, body_bytes=body, secret=secret, date="Mon, 03 Oct 2020 15:11:21 +0000")

    print("PATH:", path)
    print("BODY:", body.decode("utf-8"))
    print("Content-MD5:", headers["Content-MD5"])
    print("X-Signature:", headers["X-Signature"])


if __name__ == "__main__":
    main()

