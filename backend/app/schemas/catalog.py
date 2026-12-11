from pydantic import BaseModel, ConfigDict


class NicheOut(BaseModel):
    """Публичное представление ниши бизнеса."""

    model_config = ConfigDict(frozen=True)

    slug: str
    name: str
    emoji: str
    audience: str


class PartnerOut(BaseModel):
    """Ниша-партнёр с обоснованием синергии."""

    model_config = ConfigDict(frozen=True)

    slug: str
    name: str
    emoji: str
    why: str
    score: int


class MechanicOut(BaseModel):
    """Механика партнёрства с пояснением и оффером по умолчанию."""

    model_config = ConfigDict(frozen=True)

    slug: str
    name: str
    description: str
    how_it_works: str
    default_offer: str
