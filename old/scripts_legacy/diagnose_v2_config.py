#!/usr/bin/env python
"""
Diagnostic script for AmoCRM Chat API v2 configuration.

Checks:
1. All required env vars are set
2. HMAC signature can be generated
3. Credentials are properly formatted
"""

import os
import sys
import hashlib
import hmac
from email.utils import formatdate
from time import time

# Load .env
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

def check_env_vars():
    """Check if all required env vars are set."""
    print("=" * 80)
    print("ENVIRONMENT VARIABLES CHECK")
    print("=" * 80)
    print()

    required = {
        "AMOJO_V2_SCOPE_ID": "Scope ID (channel + account)",
        "AMOJO_V2_SECRET": "Secret key for HMAC-SHA1",
        "AMOJO_V2_BOT_REF_ID": "Bot reference ID in API чатов",
        "AMOJO_V2_SENDER_ID": "Bot internal ID (your choice)",
        "AMOJO_V2_SENDER_NAME": "Bot display name",
    }

    missing = []
    for var, desc in required.items():
        val = os.getenv(var)
        status = "✅" if val else "❌"
        print(f"{status} {var:<30} {desc}")
        if val:
            # Show first/last parts for sensitive values
            if len(val) > 20:
                print(f"   → {val[:10]}...{val[-10:]}")
            else:
                print(f"   → {val}")
        else:
            missing.append(var)
        print()

    return len(missing) == 0


def check_signature_generation():
    """Test HMAC-SHA1 signature generation."""
    print("=" * 80)
    print("SIGNATURE GENERATION TEST")
    print("=" * 80)
    print()

    secret = os.getenv("AMOJO_V2_SECRET")
    if not secret:
        print("❌ AMOJO_V2_SECRET not set, skipping signature test")
        print()
        return False

    # Test data
    method = "POST"
    body = b'{"test":"data"}'
    md5_hash = hashlib.md5(body).hexdigest().lower()
    date = formatdate(timeval=None, usegmt=True)
    content_type = "application/json"
    path = "/v2/origin/custom/test-scope-id"

    # Build string to sign
    str_to_sign = "\n".join([method, md5_hash, content_type, date, path])

    # Generate signature
    signature = hmac.new(
        secret.encode(),
        str_to_sign.encode(),
        hashlib.sha1
    ).hexdigest().lower()

    print("✅ Signature generated successfully")
    print()
    print("[Test Data]")
    print(f"  Method: {method}")
    print(f"  Body: {body.decode()}")
    print(f"  MD5: {md5_hash}")
    print()
    print("[Headers]")
    print(f"  Date: {date}")
    print(f"  Content-Type: {content_type}")
    print(f"  Content-MD5: {md5_hash}")
    print(f"  X-Signature: {signature}")
    print()

    return True


def check_scope_id_format():
    """Check SCOPE_ID format."""
    print("=" * 80)
    print("SCOPE_ID FORMAT CHECK")
    print("=" * 80)
    print()

    scope_id = os.getenv("AMOJO_V2_SCOPE_ID")
    if not scope_id:
        print("❌ AMOJO_V2_SCOPE_ID not set")
        print()
        return False

    # Expected format: {channel_id}_{account_id}
    parts = scope_id.split("_")
    if len(parts) != 2:
        print(f"❌ SCOPE_ID has incorrect format (expected 2 parts separated by _)")
        print(f"   Got: {scope_id}")
        print()
        return False

    channel_id, account_id = parts

    # Check UUID format (basic check)
    if len(channel_id) != 36 or channel_id.count("-") != 4:
        print(f"❌ CHANNEL_ID doesn't look like UUID: {channel_id}")
        print()
        return False

    if len(account_id) != 36 or account_id.count("-") != 4:
        print(f"❌ ACCOUNT_ID doesn't look like UUID: {account_id}")
        print()
        return False

    print("✅ SCOPE_ID format is correct")
    print()
    print(f"  Channel ID: {channel_id}")
    print(f"  Account ID: {account_id}")
    print()

    return True


def main():
    """Run all checks."""
    print()
    print("╔" + "=" * 78 + "╗")
    print("║" + " " * 78 + "║")
    print("║" + "  AmoCRM Chat API v2 - Configuration Diagnostic".center(78) + "║")
    print("║" + " " * 78 + "║")
    print("╚" + "=" * 78 + "╝")
    print()

    all_ok = True

    all_ok &= check_env_vars()
    all_ok &= check_scope_id_format()
    all_ok &= check_signature_generation()

    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print()

    if all_ok:
        print("✅ ALL CHECKS PASSED!")
        print()
        print("Your configuration is ready. You can now:")
        print("  1. Run: python scripts/test_v2_origin_send_message.py")
        print("  2. Run: python scripts/test_v2_integrated.py")
        print("  3. Deploy bot: python app/main.py")
        print()
        return 0
    else:
        print("❌ SOME CHECKS FAILED!")
        print()
        print("Please:")
        print("  1. Check .env file")
        print("  2. Ensure all required variables are set")
        print("  3. Verify credentials from AmoCRM channel registration")
        print()
        return 1


if __name__ == "__main__":
    sys.exit(main())

