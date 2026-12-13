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
    # Offer wording variants shown as one-tap presets in the wizard —
    # partner-facing: they may reference the mechanic itself.
    offer_examples: list[str] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )
    # Client-facing coupon wording — plain benefit, no mechanic jargon
    # ("в welcome-пакете" means nothing to the partner's client).
    client_offer_examples: list[str] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False)
    )


class FitMechanic(SQLModel, table=True):
    """Mechanic recommended for a specific pair, with its pitch template."""

    __tablename__ = "fit_mechanics"

    id: int | None = Field(default=None, primary_key=True)
    partner_fit_id: int = Field(foreign_key="partner_fits.id", index=True)
    mechanic_id: int = Field(foreign_key="mechanics.id")
    pitch_template: str = ""
