from sqlmodel import Field, SQLModel


class Niche(SQLModel, table=True):
    """Business type (beauty salon, coffee shop, ...)."""

    __tablename__ = "niches"

    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True)
    name: str
    emoji: str = ""
    audience: str = ""
