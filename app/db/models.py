"""ORM models.

Keep this file thin. Adding a model? Add it here so `Base.metadata`
picks it up via the single `from app.db import models` import chain.
"""

from __future__ import annotations

import datetime

from sqlalchemy import TIMESTAMP, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.settings import now_tashkent


class AmoCRMToken(Base):
    """Current amoCRM OAuth access/refresh token pair.

    Only the most recent row (highest id) is considered valid — the OAuth
    lifecycle helpers always read `ORDER BY id DESC LIMIT 1` and upsert
    onto that row.
    """

    __tablename__ = "amocrm_token"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    access_token: Mapped[str] = mapped_column()
    refresh_token: Mapped[str] = mapped_column()
    expires_at: Mapped[datetime.datetime] = mapped_column(TIMESTAMP(timezone=True))
    created_at: Mapped[datetime.datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=now_tashkent
    )
