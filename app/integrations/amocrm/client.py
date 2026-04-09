"""Shared httpx client factories for amoCRM.

Two distinct HTTP surfaces live under amoCRM:

- **REST v4** (`{subdomain}.amocrm.ru/api/v4/...`) — Bearer OAuth token.
  Used for leads, contacts, talks, status updates.

- **amojo Chat API v1** (`amojo.amocrm.ru/v1/chats/...`) — X-Auth-Token
  (browser session header). Used for the one working chat-send path.

Both share the same `User-Agent` but differ in base URL and auth. Always
instantiate these via the context-manager helpers below so connections
are cleaned up properly.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from app.settings import settings


def rest_headers(access_token: str) -> dict[str, str]:
    """REST v4 Bearer headers."""
    return {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": settings.amojo_user_agent,
    }


def amojo_headers() -> dict[str, str]:
    """amojo X-Auth-Token headers (browser-session mode)."""
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "User-Agent": settings.amojo_user_agent,
        "X-Auth-Token": settings.amojo_x_auth_token,
    }
    if settings.amojo_origin:
        headers["Origin"] = settings.amojo_origin
    if settings.amojo_referer:
        headers["Referer"] = settings.amojo_referer
    return headers


@asynccontextmanager
async def rest_client(timeout: float = 20.0) -> AsyncIterator[httpx.AsyncClient]:
    """Context-managed httpx client bound to the REST v4 base URL."""
    async with httpx.AsyncClient(
        base_url=settings.amocrm_base_url,
        timeout=timeout,
    ) as client:
        yield client


@asynccontextmanager
async def amojo_client(timeout: float = 25.0) -> AsyncIterator[httpx.AsyncClient]:
    """Context-managed httpx client for amojo endpoints."""
    async with httpx.AsyncClient(
        base_url="https://amojo.amocrm.ru",
        timeout=timeout,
    ) as client:
        yield client
