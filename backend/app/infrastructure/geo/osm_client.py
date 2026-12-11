"""OpenStreetMap client: Nominatim (геокодинг) + Overpass (поиск рядом).

Публичные эндпоинты OSM жёстко лимитированы (Nominatim — 1 rps с
User-Agent), поэтому клиент тонкий: кэширование — уровнем выше, в
NearbyService через GeoCacheRepository. Overpass деградирует часто,
поэтому инстансы перебираются по списку OSM_OVERPASS_URLS.
"""

import httpx

from app.core.settings import Settings
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.client import GeoSearchClient


class OsmClient(GeoSearchClient):
    """Async-реализация geo-поиска поверх публичных API OSM."""

    def __init__(self, config: Settings) -> None:
        """Create the HTTP client with required headers and timeouts.

        Args:
            config: Настройки с URL провайдеров и таймаутом.
        """
        self._config = config
        self._http = httpx.AsyncClient(
            headers={"User-Agent": config.OSM_USER_AGENT},
            timeout=httpx.Timeout(config.GEO_TIMEOUT_SECONDS, connect=10.0),
        )

    async def geocode(self, address: str) -> dict | None:
        """Resolve an address via Nominatim.

        Args:
            address: Адрес в свободной форме.

        Returns:
            dict с lat/lon/display или None, если адрес не найден.

        Raises:
            ExternalServiceError: Геокодер недоступен или ответил ошибкой.
        """
        params = {
            "q": address,
            "format": "json",
            "limit": 1,
            "countrycodes": "ru",
        }
        try:
            resp = await self._http.get(self._config.OSM_NOMINATIM_URL, params=params)
            resp.raise_for_status()
            results = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalServiceError(f"Nominatim request failed: {exc}") from exc

        if not results:
            return None

        hit = results[0]
        return {
            "lat": float(hit["lat"]),
            "lon": float(hit["lon"]),
            "display": hit["display_name"],
        }

    async def find_places(
        self,
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
        radius_m: int,
    ) -> list[dict]:
        """Query Overpass mirrors for named businesses near the point.

        Args:
            lat: Широта точки поиска.
            lon: Долгота точки поиска.
            tags: Пары (ключ, значение) OSM-тегов категории.
            radius_m: Радиус поиска в метрах.

        Returns:
            Элементы Overpass с тегами и координатами.

        Raises:
            ExternalServiceError: Все зеркала Overpass недоступны.
        """
        selectors = "".join(
            f'nwr(around:{radius_m},{lat},{lon})["{k}"="{v}"];' for k, v in tags
        )
        query = f"[out:json][timeout:25];({selectors});out center tags 40;"

        last_error: Exception | None = None
        for base_url in self._config.OSM_OVERPASS_URLS.split(","):
            try:
                resp = await self._http.post(
                    base_url.strip(), data={"data": query}
                )
                resp.raise_for_status()
                return resp.json().get("elements", [])
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc

        raise ExternalServiceError(f"Overpass request failed: {last_error}")

    async def aclose(self) -> None:
        """Release the HTTP connection pool."""
        await self._http.aclose()
