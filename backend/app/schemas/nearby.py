from pydantic import BaseModel, ConfigDict


class NearbyPlace(BaseModel):
    """A real business near the user's point."""

    model_config = ConfigDict(frozen=True)

    name: str
    category: str
    distance_m: int
    address: str | None


class NearbyOut(BaseModel):
    """Geocode result plus found partner businesses."""

    model_config = ConfigDict(frozen=True)

    query: str
    resolved_address: str
    places: list[NearbyPlace]
