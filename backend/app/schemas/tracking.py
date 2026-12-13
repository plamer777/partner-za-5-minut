"""Tracking DTOs shared by the API and the Telegram bot."""

from pydantic import BaseModel, ConfigDict


class TrackedCard(BaseModel):
    """One subscribed proposal as the bot lists or notifies about it."""

    model_config = ConfigDict(frozen=True)

    proposal_id: str
    track_code: str | None
    from_label: str
    to_label: str
    views: int
    status: str

    @property
    def title(self) -> str:
        """Human pair label like "Кофейня «Зерно» → Стоматология «Дент»"."""
        return f"{self.from_label} → {self.to_label}"
