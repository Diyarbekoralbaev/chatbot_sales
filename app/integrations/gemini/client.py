"""Gemini SDK wrapper with transient-error retry.

The google-genai SDK is synchronous, so we run generation in a worker
thread via ``asyncio.to_thread``.

Retry policy: exponential backoff (2s → 4s → 8s, up to 4 attempts total)
on 503 UNAVAILABLE, 429 RESOURCE_EXHAUSTED, "overloaded", "high demand".
Permanent errors (auth, quota=0, model not found) fail fast.
"""

from __future__ import annotations

import asyncio
import logging

from google import genai

from app.settings import settings

logger = logging.getLogger(__name__)

_TRANSIENT_MARKERS = (
    "503",
    "UNAVAILABLE",
    "429",
    "RESOURCE_EXHAUSTED",
    "overloaded",
    "high demand",
)
_MAX_ATTEMPTS = 4


class GeminiClient:
    """Singleton-like Gemini client wrapper."""

    def __init__(self, api_key: str, model: str) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    async def generate(self, *, system_text: str, user_text: str) -> str:
        """Call Gemini with combined prompt, return stripped text response."""
        prompt = f"{system_text}\n\n{user_text}"

        def _call() -> str:
            resp = self._client.models.generate_content(model=self._model, contents=prompt)
            return (resp.text or "").strip()

        last_exc: Exception | None = None
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                text = await asyncio.to_thread(_call)
                if not text:
                    raise RuntimeError("Gemini returned empty response")
                logger.info(
                    "gemini.generated",
                    extra={"attempt": attempt, "chars": len(text)},
                )
                return text
            except Exception as e:
                last_exc = e
                msg = str(e)
                if attempt == _MAX_ATTEMPTS or not any(m in msg for m in _TRANSIENT_MARKERS):
                    logger.error(
                        "gemini.failed",
                        extra={"attempt": attempt, "error": msg[:300]},
                    )
                    raise
                delay = 2**attempt  # 2, 4, 8 seconds
                logger.warning(
                    "gemini.transient_error",
                    extra={"attempt": attempt, "error": msg[:200], "retry_in_s": delay},
                )
                await asyncio.sleep(delay)

        # Unreachable — the loop either returns or raises
        raise last_exc or RuntimeError("Gemini retry loop exited unexpectedly")


_client: GeminiClient | None = None


def get_gemini_client() -> GeminiClient:
    """Return the module-level GeminiClient, creating it on first call."""
    global _client
    if _client is None:
        _client = GeminiClient(api_key=settings.gemini_api_key, model=settings.gemini_model)
    return _client
