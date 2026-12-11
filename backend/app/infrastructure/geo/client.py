"""Контракт geo-поискового клиента (граница системы — внешняя сеть)."""

from abc import ABC, abstractmethod


class GeoSearchClient(ABC):
    """Поиск реальных бизнесов по адресу и категории."""

    @abstractmethod
    async def geocode(self, address: str) -> dict | None:
        """Resolve an address string to coordinates.

        Args:
            address: Адрес в свободной форме.

        Returns:
            dict с lat/lon/display или None, если адрес не найден.

        Raises:
            ExternalServiceError: Геокодер недоступен или ответил ошибкой.
        """

    @abstractmethod
    async def find_places(
        self,
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
        radius_m: int,
    ) -> list[dict]:
        """List businesses near the point matching OSM tags.

        Args:
            lat: Широта точки поиска.
            lon: Долгота точки поиска.
            tags: Пары (ключ, значение) OSM-тегов категории.
            radius_m: Радиус поиска в метрах.

        Returns:
            Сырые элементы выборки с тегами и координатами.

        Raises:
            ExternalServiceError: Провайдер недоступен или ответил ошибкой.
        """

    @abstractmethod
    async def aclose(self) -> None:
        """Release the client resources (HTTP pool и т.п.)."""
