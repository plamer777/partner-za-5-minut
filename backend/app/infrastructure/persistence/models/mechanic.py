from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class Mechanic(SQLModel, table=True):
    """Partnership mechanic: cross coupons, gift with a check, ..."""

    __tablename__ = "mechanics"

    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True)
    name: str
    description: str
    how_it_works: str = ""
    default_offer: str = ""
    # One-tap offer presets: each row pairs the partner-facing wording
    # ({offer}) with the client-facing coupon text ({coupon}) — picking a
    # preset fills both fields, the texts must never diverge.
    offer_presets: list[dict] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )


class FitMechanic(SQLModel, table=True):
    """Mechanic recommended for a specific pair, with its pitch template."""

    __tablename__ = "fit_mechanics"

    id: int | None = Field(default=None, primary_key=True)
    partner_fit_id: int = Field(foreign_key="partner_fits.id", index=True)
    mechanic_id: int = Field(foreign_key="mechanics.id")
    pitch_template: str = ""
    # Offer presets authored for THIS niche pair — the mechanic-level
    # list is generic and would leak foreign products into the pair
    # (a dentistry must not suggest "бесплатный десерт").
    offer_presets: list[dict] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )
