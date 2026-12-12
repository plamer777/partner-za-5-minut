from pydantic import BaseModel, ConfigDict, Field


class NearbyQuery(BaseModel):
    """GET /nearby parameters: free address or picked coordinates."""

    model_config = ConfigDict(frozen=True)

    address: str | None = Field(default=None, min_length=3)
    lat: float | None = None
    lon: float | None = None
    display: str | None = None
    niche_slug: str


class NearbyPlace(BaseModel):
    """A real business near the user's point."""

    model_config = ConfigDict(frozen=True)

    name: str
    category: str
    distance_m: int
    address: str | None
    phone: str | None = None
    website: str | None = None
    email: str | None = None
    telegram: str | None = None
    instagram: str | None = None


class NearbyOut(BaseModel):
    """Geocode result plus found partner businesses."""

    model_config = ConfigDict(frozen=True)

    query: str
    resolved_address: str
    places: list[NearbyPlace]


class AddressSuggestion(BaseModel):
    """One address candidate for the autocomplete dropdown."""

    model_config = ConfigDict(frozen=True)

    display: str
    lat: float
    lon: float


class SuggestOut(BaseModel):
    """Autocomplete candidates for a partial address query."""

    model_config = ConfigDict(frozen=True)

    query: str
    suggestions: list[AddressSuggestion]
