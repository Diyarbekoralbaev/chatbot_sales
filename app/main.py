"""FastAPI application entry point.

Run locally:
    python app/main.py
or:
    uvicorn app.main:app --host 0.0.0.0 --port 2222

Startup:
- Configures structured logging
- Creates DB tables (idempotent)
- Mounts all routers (webhook, oauth, tokens, health)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, oauth, tokens, webhook
from app.db.base import create_db_and_tables
from app.logging_config import configure_logging
from app.settings import settings

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "app.starting",
        extra={
            "version": "0.2.0",
            "port": settings.http_port,
            "gemini_model": settings.gemini_model,
            "subdomain": settings.amocrm_subdomain,
        },
    )
    await create_db_and_tables()
    yield
    logger.info("app.stopping")


app = FastAPI(
    title="Chatbot Sales",
    description="AmoCRM AI sales chatbot (Gemini + X-Auth-Token chat send)",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(webhook.router)
app.include_router(oauth.router)
app.include_router(tokens.router)


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.http_host,
        port=settings.http_port,
        reload=False,
    )
