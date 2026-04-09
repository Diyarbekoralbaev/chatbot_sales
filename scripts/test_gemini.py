"""Quick Gemini connectivity test.

Usage:
    python scripts\test_gemini.py

Requires:
- GEMINI_API_KEY in .env
- Optional: GEMINI_MODEL (default: gemini-3-flash-preview)

If google-genai SDK is installed, uses it; otherwise uses REST.
"""

import asyncio
import os
import sys

from dotenv import load_dotenv

# Ensure repo root on sys.path
import os as _os

REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from app.functions.ai_handler import _gemini_generate  # noqa: E402


async def main() -> None:
    load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    model = os.getenv("GEMINI_MODEL", "gemini-3-flash-preview")

    text = await _gemini_generate(
        api_key=api_key,
        model=model,
        system_text="You are a helpful assistant.",
        user_text="Explain how AI works in a few words.",
    )

    print(text)


if __name__ == "__main__":
    asyncio.run(main())

