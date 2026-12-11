from datetime import datetime

from sqlmodel import Field, SQLModel

from app.infrastructure.persistence.models.base import utcnow


class GeoCache(SQLModel, table=True):
    """Cached geocoder and Overpass responses (external APIs are limited)."""

    __tablename__ = "geo_cache"

    id: int | None = Field(default=None, primary_key=True)
    cache_key: str = Field(unique=True, index=True)
    payload: str = ""
    created_at: datetime = Field(default_factory=utcnow)
