from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProposalCreate(BaseModel):
    """Вводы мастера для генерации предложения."""

    from_slug: str
    to_slug: str
    mechanic_slug: str
    to_business_name: str | None = Field(default=None, max_length=200)
    to_business_address: str | None = Field(default=None, max_length=300)
    author_name: str | None = Field(default=None, max_length=80)
    offer_text: str = Field(default="", max_length=200)


class ProposalOut(BaseModel):
    """Публичная карточка предложения по share-ссылке."""

    model_config = ConfigDict(frozen=True)

    id: str
    share_path: str
    from_niche: str
    to_niche: str
    mechanic_name: str
    to_business_name: str | None
    to_business_address: str | None
    author_name: str | None
    offer_text: str
    pitch_text: str
    views: int
    created_at: datetime
