"""Raw OSM point of interest of a niche in a city."""

from datetime import datetime

from sqlalchemy import Index
from sqlmodel import Field, SQLModel

from app.infrastructure.persistence.models.base import utcnow


class NichePoi(SQLModel, table=True):
    """One downloaded POI coordinate; raw material for measurements.

    Attributes:
        niche_slug: Niche the point belongs to.
        city: City bbox the point was fetched for.
        lat: Latitude.
        lon: Longitude.
        fetched_at: When the point set was (re)downloaded.
    """

    __tablename__ = "niche_pois"
    # Composite index for the bbox prefilter in adjacency lookups.
    __table_args__ = (
        Index("ix_niche_pois_lookup", "niche_slug", "city", "lat", "lon"),
    )

    id: int | None = Field(default=None, primary_key=True)
    niche_slug: str = Field(index=True)
    city: str
    lat: float
    lon: float
    fetched_at: datetime = Field(default_factory=utcnow)
