"""Centralized application settings.

All environment variables are loaded here via Pydantic BaseSettings.
Import `settings` from this module — do NOT call `os.getenv` elsewhere.

Validation is strict and fail-fast: the app will refuse to start if a
required variable is missing or malformed. This prevents "works in dev,
crashes at 3am in prod" bugs.
"""

from __future__ import annotations

import datetime
from functools import lru_cache

import pytz
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

TASHKENT_TZ = pytz.timezone("Asia/Tashkent")


def now_tashkent() -> datetime.datetime:
    """Return current time in Asia/Tashkent timezone.

    Used anywhere we store or compare timestamps that users will see.
    """
    return datetime.datetime.now(TASHKENT_TZ)


class Settings(BaseSettings):
    """All environment-driven configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ─── amoCRM REST v4 API (OAuth) ─────────────────────────────
    amocrm_base_url: str = Field(
        description="amoCRM account root URL, e.g. https://yourname.amocrm.ru"
    )
    amocrm_subdomain: str = Field(description="amoCRM account subdomain, e.g. yourname")
    amocrm_client_id: str = Field(description="OAuth integration client ID (UUID)")
    amocrm_client_secret: str = Field(description="OAuth integration client secret")
    amocrm_redirect_uri: str = Field(
        description="OAuth redirect URI registered with the integration"
    )

    # ─── amoCRM Chat API v1 (X-Auth-Token) — PRIMARY send path ──
    amojo_scope_id: str = Field(
        description=(
            "amoCRM account's amojo account ID (UUID). "
            "Grab from the first UUID in the browser network tab: "
            "POST https://amojo.amocrm.ru/v1/chats/{THIS_UUID}/{chat_id}/messages"
        ),
    )
    amojo_x_auth_token: str = Field(
        description=(
            "Browser session X-Auth-Token for the sending manager. "
            "Open amoCRM in Chrome → Network tab → send any chat message → "
            "copy the `x-auth-token` request header value."
        ),
    )
    amojo_origin: str = Field(
        default="",
        description="Origin header to send with amojo requests (e.g. https://yourname.amocrm.ru)",
    )
    amojo_referer: str = Field(
        default="",
        description="Referer header (e.g. https://yourname.amocrm.ru/)",
    )
    amojo_user_agent: str = Field(
        default=(
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
        ),
        description="User-Agent header for amojo requests",
    )
    amojo_persona_name: str = Field(
        default="AI Bot",
        description="Display name of the sending bot/manager in the amoCRM chat timeline",
    )
    amojo_persona_avatar: str = Field(
        default="",
        description="Avatar URL of the sending persona",
    )

    # ─── amojo Chat API v2 custom-origin (READ-ONLY history) ────
    # These two credentials are only used to fetch chat history for prompt
    # context — NOT for sending replies (that path is the 352 dead end).
    # Leave empty to disable the v2-history source; timeline fallback still works.
    amojo_v2_scope_id: str = Field(
        default="",
        description="v2 custom-origin scope_id, ONLY for history fetching",
    )
    amojo_v2_secret: str = Field(
        default="",
        description="v2 custom-origin HMAC secret, ONLY for history fetching",
    )

    # ─── Google Gemini ──────────────────────────────────────────
    gemini_api_key: str = Field(description="Google AI Studio API key")
    gemini_model: str = Field(
        default="gemini-3-flash-preview",
        description="Gemini model name (e.g. gemini-2.5-flash, gemini-3-flash-preview)",
    )

    # ─── PostgreSQL (OAuth token storage) ───────────────────────
    db_host: str = Field(default="127.0.0.1")
    db_port: int = Field(default=5432)
    db_name: str = Field(default="chatbot")
    db_user: str = Field(default="postgres")
    db_pass: str = Field(default="")

    # ─── Runtime ────────────────────────────────────────────────
    log_level: str = Field(default="INFO", description="Root logger level")
    http_host: str = Field(default="0.0.0.0", description="Uvicorn bind host")
    http_port: int = Field(default=2222, description="Uvicorn bind port")

    @field_validator("amocrm_base_url", "amocrm_redirect_uri", "amojo_origin", "amojo_referer")
    @classmethod
    def _strip_trailing_slash(cls, v: str) -> str:
        if not v:
            return v
        return v.rstrip("/") if not v.endswith("://") else v

    @property
    def database_url(self) -> str:
        """Async SQLAlchemy DSN."""
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_pass}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the validated Settings instance (cached)."""
    return Settings()  # type: ignore[call-arg]


# Convenience module-level instance — import this, not the class.
settings = get_settings()
