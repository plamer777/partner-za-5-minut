from pydantic import BaseModel, ConfigDict


class NicheOut(BaseModel):
    """Business niche card for the wizard."""

    model_config = ConfigDict(frozen=True)

    slug: str
    name: str
    emoji: str
    audience: str


class PartnerOut(BaseModel):
    """Partner niche with the synergy rationale."""

    model_config = ConfigDict(frozen=True)

    slug: str
    name: str
    emoji: str
    why: str
    score: int
    measured_pct: int | None = None
    measured_total: int | None = None


class MechanicOut(BaseModel):
    """Partnership mechanic with explanation and default offer."""

    model_config = ConfigDict(frozen=True)

    slug: str
    name: str
    description: str
    how_it_works: str
    default_offer: str
    offer_examples: list[str] = []
    client_offer_examples: list[str] = []
