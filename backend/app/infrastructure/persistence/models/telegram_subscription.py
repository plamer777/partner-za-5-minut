"""Telegram chat subscribed to a proposal's view/response events."""

from datetime import datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.infrastructure.persistence.models.base import utcnow


class TelegramSubscription(SQLModel, table=True):
    """One chat notified whenever one proposal gets views or a response."""

    __tablename__ = "telegram_subscriptions"
    __table_args__ = (
        UniqueConstraint("proposal_id", "chat_id", name="uq_tracking_pair"),
    )

    id: int | None = Field(default=None, primary_key=True)
    proposal_id: str = Field(foreign_key="proposals.id", index=True)
    chat_id: int = Field(index=True)
    created_at: datetime = Field(default_factory=utcnow)
