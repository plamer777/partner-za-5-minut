from pydantic import BaseModel, ConfigDict


class NearbyPlace(BaseModel):
    """Реальный бизнес рядом с точкой пользователя."""

    model_config = ConfigDict(frozen=True)

    name: str
    category: str
    distance_m: int
    address: str | None = None


class NearbyOut(BaseModel):
    """Ответ поиска: разрешённый адрес и найденные места."""

    model_config = ConfigDict(frozen=True)

    query: str
    resolved_address: str
    places: list[NearbyPlace]
