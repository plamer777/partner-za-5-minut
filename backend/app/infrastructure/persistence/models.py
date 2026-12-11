from datetime import datetime, timezone
from uuid import uuid4

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    """Return the current UTC timestamp for default values.

    Returns:
        Текущее время в UTC для default_factory полей.
    """
    return datetime.now(timezone.utc)


class Niche(SQLModel, table=True):
    """Тип бизнеса (салон красоты, кофейня, ...)."""

    __tablename__ = "niches"

    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True)
    name: str
    emoji: str = ""
    audience: str = ""


class PartnerFit(SQLModel, table=True):
    """Синергия двух ниш: кому и почему подходит партнёр."""

    __tablename__ = "partner_fits"

    id: int | None = Field(default=None, primary_key=True)
    from_niche_id: int = Field(foreign_key="niches.id", index=True)
    to_niche_id: int = Field(foreign_key="niches.id")
    why: str
    score: int = 70


class Mechanic(SQLModel, table=True):
    """Механика партнёрства: взаимные купоны, подарок к чеку, ..."""

    __tablename__ = "mechanics"

    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True)
    name: str
    description: str
    how_it_works: str = ""
    default_offer: str = ""


class FitMechanic(SQLModel, table=True):
    """Механика, рекомендованная конкретной связке, с шаблоном питча."""

    __tablename__ = "fit_mechanics"

    id: int | None = Field(default=None, primary_key=True)
    partner_fit_id: int = Field(foreign_key="partner_fits.id", index=True)
    mechanic_id: int = Field(foreign_key="mechanics.id")
    pitch_template: str = ""


class Proposal(SQLModel, table=True):
    """Сгенерированное предложение о партнёрстве с публичной ссылкой."""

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
    """Кэш ответов геокодера и Overpass (внешние API лимитированы)."""

    __tablename__ = "geo_cache"

    id: int | None = Field(default=None, primary_key=True)
    cache_key: str = Field(unique=True, index=True)
    payload: str = ""
    created_at: datetime = Field(default_factory=utcnow)
