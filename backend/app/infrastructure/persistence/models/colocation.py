"""Measured co-location of a niche pair in a city."""

from datetime import datetime

from sqlmodel import Field, SQLModel

from app.infrastructure.persistence.models.base import utcnow


class NicheColocation(SQLModel, table=True):
    """Share of from-niche POIs having a to-niche POI within the radius.

    Attributes:
        from_slug: Source niche slug.
        to_slug: Partner niche slug.
        city: City the measurement was taken in.
        total: From-niche POIs in the city bbox.
        near: Of them, POIs with a partner POI inside the radius.
        pct: near/total as a percentage.
        measured_at: When the measurement was taken.
    """

    __tablename__ = "niche_colocations"

    id: int | None = Field(default=None, primary_key=True)
    from_slug: str = Field(index=True)
    to_slug: str
    city: str
    total: int
    near: int
    pct: int
    measured_at: datetime = Field(default_factory=utcnow)
