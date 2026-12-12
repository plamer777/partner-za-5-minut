"""Raw OSM point of interest of a niche in a city."""

from datetime import datetime

from sqlalchemy import Column, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.infrastructure.persistence.models.base import utcnow


class NichePoi(SQLModel, table=True):
    """One downloaded POI; serves both measurements and local nearby search.

    Attributes:
        niche_slug: Niche the point belongs to.
        city: City bbox the point was fetched for.
        lat: Latitude.
        lon: Longitude.
        osm_id: OSM object id in "N123"/"W123"/"R123" form (address lookups).
        name: POI name — points without one stay raw material only.
        tags: Full OSM tag set (address, contacts) for place cards.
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
    osm_id: str | None = None
    name: str | None = None
    tags: dict | None = Field(
        default=None, sa_column=Column(JSONB, nullable=True)
    )
    fetched_at: datetime = Field(default_factory=utcnow)
