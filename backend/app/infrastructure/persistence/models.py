from datetime import UTC, datetime
from uuid import uuid4

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    """Return the current UTC timestamp for default values.

    Returns:
        Current time in UTC for `default_factory` fields.
    """
    return datetime.now(UTC)


class Niche(SQLModel, table=True):
    """Business type (beauty salon, coffee shop, ...)."""

    __tablename__ = "niches"

    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True)
    name: str
    emoji: str = ""
    audience: str = ""


class PartnerFit(SQLModel, table=True):
    """Synergy between two niches: who fits whom and why."""

    __tablename__ = "partner_fits"

    id: int | None = Field(default=None, primary_key=True)
    from_niche_id: int = Field(foreign_key="niches.id", index=True)
    to_niche_id: int = Field(foreign_key="niches.id")
    why: str
    score: int = 70


class Mechanic(SQLModel, table=True):
    """Partnership mechanic: cross coupons, gift with a check, ..."""

    __tablename__ = "mechanics"

    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True)
    name: str
    description: str
    how_it_works: str = ""
    default_offer: str = ""


class FitMechanic(SQLModel, table=True):
    """Mechanic recommended for a specific pair, with its pitch template."""

    __tablename__ = "fit_mechanics"

    id: int | None = Field(default=None, primary_key=True)
    partner_fit_id: int = Field(foreign_key="partner_fits.id", index=True)
    mechanic_id: int = Field(foreign_key="mechanics.id")
    pitch_template: str = ""


class Proposal(SQLModel, table=True):
    """Generated partnership proposal reachable by a public link."""

    __tablename__ = "proposals"

    id: str = Field(default_factory=lambda: uuid4().hex[:12], primary_key=True)
    from_niche_id: int = Field(foreign_key="niches.id")
    to_niche_id: int = Field(foreign_key="niches.id")
    mechanic_id: int = Field(foreign_key="mechanics.id")
    to_business_name: str | None = None
    to_business_address: str | None = None
    author_name: str | None = None
    offer_text: str = ""
    pitch_text: str = ""
    views: int = 0
    created_at: datetime = Field(default_factory=utcnow)


class GeoCache(SQLModel, table=True):
    """Cached geocoder and Overpass responses (external APIs are limited)."""

    __tablename__ = "geo_cache"

    id: int | None = Field(default=None, primary_key=True)
    cache_key: str = Field(unique=True, index=True)
    payload: str = ""
    created_at: datetime = Field(default_factory=utcnow)
