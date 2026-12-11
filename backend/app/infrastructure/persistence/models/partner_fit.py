from sqlmodel import Field, SQLModel


class PartnerFit(SQLModel, table=True):
    """Synergy between two niches: who fits whom and why."""

    __tablename__ = "partner_fits"

    id: int | None = Field(default=None, primary_key=True)
    from_niche_id: int = Field(foreign_key="niches.id", index=True)
    to_niche_id: int = Field(foreign_key="niches.id")
    why: str
    score: int = 70
