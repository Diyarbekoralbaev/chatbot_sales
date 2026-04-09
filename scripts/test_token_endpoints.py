#!/usr/bin/env python
"""
Test the token endpoints.

Make sure the app is running first:
  python app/main.py

Then run this script:
  python scripts/test_token_endpoints.py
"""

import httpx
import asyncio
import json

BASE_URL = "http://localhost:2222"


async def test_get_token():
    """Test GET /api/amocrm/token"""
    print()
    print("=" * 80)
    print("TEST 1: GET /api/amocrm/token")
    print("=" * 80)
    print()
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{BASE_URL}/api/amocrm/token", timeout=10)
        
        print(f"Status: {response.status_code}")
        data = response.json()
        
        if response.status_code == 200:
            print("✅ SUCCESS!")
            print()
            print(f"  Access Token: {data['access_token'][:50]}...")
            print(f"  Expires At: {data['expires_at']}")
            print(f"  Valid: {data['valid']}")
            print(f"  Message: {data['message']}")
        else:
            print("❌ FAILED!")
            print(f"  Response: {json.dumps(data, indent=2)}")
        
    except Exception as e:
        print(f"❌ ERROR: {e}")


async def test_token_status():
    """Test GET /api/amocrm/token/status"""
    print()
    print("=" * 80)
    print("TEST 2: GET /api/amocrm/token/status")
    print("=" * 80)
    print()
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{BASE_URL}/api/amocrm/token/status", timeout=10)
        
        print(f"Status: {response.status_code}")
        data = response.json()
        
        if response.status_code == 200:
            print("✅ SUCCESS!")
            print()
            print(f"  Has Token: {data['has_token']}")
            print(f"  Is Expired: {data['is_expired']}")
            print(f"  Is Expiring Soon: {data['is_expiring_soon']}")
            print(f"  Expires At: {data['expires_at']}")
            print(f"  Time Until Expiry: {data['time_until_expiry_seconds']} seconds")
            print(f"  Message: {data['message']}")
        else:
            print("❌ FAILED!")
            print(f"  Response: {json.dumps(data, indent=2)}")
        
    except Exception as e:
        print(f"❌ ERROR: {e}")


async def test_refresh_token():
    """Test POST /api/amocrm/token/refresh"""
    print()
    print("=" * 80)
    print("TEST 3: POST /api/amocrm/token/refresh")
    print("=" * 80)
    print()
    
    confirm = input("This will refresh the token. Continue? (y/n): ").strip().lower()
    if confirm != 'y':
        print("Skipped")
        return
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(f"{BASE_URL}/api/amocrm/token/refresh", timeout=10)
        
        print(f"Status: {response.status_code}")
        data = response.json()
        
        if response.status_code == 200:
            print("✅ SUCCESS!")
            print()
            print(f"  Access Token: {data['access_token'][:50]}...")
            print(f"  Refresh Token: {data['refresh_token']}")
            print(f"  Expires At: {data['expires_at']}")
            print(f"  Message: {data['message']}")
        else:
            print("❌ FAILED!")
            print(f"  Response: {json.dumps(data, indent=2)}")
        
    except Exception as e:
        print(f"❌ ERROR: {e}")


async def main():
    """Run all tests."""
    print()
    print("╔" + "=" * 78 + "╗")
    print("║" + " " * 20 + "Token API Endpoints Test" + " " * 34 + "║")
    print("╚" + "=" * 78 + "╝")
    
    await test_get_token()
    await test_token_status()
    await test_refresh_token()
    
    print()
    print("=" * 80)
    print("Tests completed!")
    print("=" * 80)
    print()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nCancelled by user")
    except Exception as e:
        print(f"\n\nError: {e}")

