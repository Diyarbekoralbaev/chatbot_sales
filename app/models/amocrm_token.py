from sqlalchemy import Integer, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

import datetime

from app.db.base import Base
from app.config import now_tashkent


class AmoCRMToken(Base):
    __tablename__ = 'amocrm_token'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    access_token: Mapped[str] = mapped_column()
    refresh_token: Mapped[str] = mapped_column()

    # Store as tz-aware timestamp so comparisons are consistent.
    expires_at: Mapped[datetime.datetime] = mapped_column(TIMESTAMP(timezone=True))

    created_at: Mapped[datetime.datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=now_tashkent
    )