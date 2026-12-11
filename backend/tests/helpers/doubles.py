"""Test doubles for system boundaries: the geo-search client.

Дубль держит контракт `GeoSearchClient`: каждый вызов записывается,
ответ задаётся скриптом в самом тесте, ошибки инжектируются исключением.
"""

from app.infrastructure.geo.client import GeoSearchClient


class FakeGeoClient(GeoSearchClient):
    """Scripted geo provider: canned geocode/places results, recorded calls."""

    def __init__(self) -> None:
        """Start with an empty script and call log."""
        self.geocode_result: dict | None = None
        self.geocode_error: Exception | None = None
        self.places_result: list[dict] = []
        self.places_error: Exception | None = None
        self.geocode_calls: list[str] = []
        self.places_calls: list[tuple[float, float, int]] = []
        self.closed = False

    async def geocode(self, address: str) -> dict | None:
        """Return the scripted geocode result, recording the call.

        Args:
            address: Адрес из запроса.

        Returns:
            Заданный тестом результат или None.

        Raises:
            Exception: Заданная тестом ошибка.
        """
        self.geocode_calls.append(address)
        if self.geocode_error is not None:
            raise self.geocode_error
        return self.geocode_result

    async def find_places(
        self,
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
        radius_m: int,
    ) -> list[dict]:
        """Return scripted elements, recording the call.

        Args:
            lat: Широта центра.
            lon: Долгота центра.
            tags: OSM-теги категории.
            radius_m: Радиус поиска.

        Returns:
            Заданный тестом список элементов.

        Raises:
            Exception: Заданная тестом ошибка.
        """
        self.places_calls.append((lat, lon, radius_m))
        if self.places_error is not None:
            raise self.places_error
        return self.places_result

    async def aclose(self) -> None:
        """Record that the client was closed."""
        self.closed = True
