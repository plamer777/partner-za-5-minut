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


class FitMechanic(SQLModel, table=True):
    """Mechanic recommended for a specific pair, with its pitch template."""

    __tablename__ = "fit_mechanics"

    id: int | None = Field(default=None, primary_key=True)
    partner_fit_id: int = Field(foreign_key="partner_fits.id", index=True)
    mechanic_id: int = Field(foreign_key="mechanics.id")
    pitch_template: str = ""
