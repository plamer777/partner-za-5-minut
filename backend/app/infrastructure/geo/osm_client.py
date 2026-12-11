"""OpenStreetMap client: Nominatim (geocoding) + Overpass (nearby search).

The public OSM endpoints are heavily rate-limited (Nominatim allows 1 rps
with a User-Agent), so the client stays thin: caching lives one level up,
in NearbyService via GeoCacheRepository. Overpass degrades frequently —
its instances are tried in OSM_OVERPASS_URLS order.
"""

import httpx

from app.core.settings import Settings
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.client import GeoSearchClient


class OsmClient(GeoSearchClient):
    """Async geo search over the public OSM APIs."""

    def __init__(self, config: Settings) -> None:
        """Create the HTTP client with required headers and timeouts.

        Args:
            config: Settings carrying provider URLs and the timeout.
        """
        self._config = config
        self._http = httpx.AsyncClient(
            headers={"User-Agent": config.OSM_USER_AGENT},
            timeout=httpx.Timeout(config.GEO_TIMEOUT_SECONDS, connect=10.0),
        )

    async def geocode(self, address: str) -> dict | None:
        """Resolve an address via Nominatim.

        Args:
            address: Free-form address.

        Returns:
            dict (lat, lon, display) or None when the address misses.

        Raises:
            ExternalServiceError: Geocoder unreachable or erroring.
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
            raise ExternalServiceError("Nominatim", exc) from exc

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
            lat: Latitude of the search centre.
            lon: Longitude of the search centre.
            tags: (key, value) OSM tag pairs of the category.
            radius_m: Search radius in metres.

        Returns:
            Overpass elements with tags and coordinates.

        Raises:
            ExternalServiceError: Every Overpass mirror failed.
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

        raise ExternalServiceError("Overpass", last_error)

    async def aclose(self) -> None:
        """Release the HTTP connection pool."""
        await self._http.aclose()
