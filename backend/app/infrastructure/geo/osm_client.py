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

    async def suggest(self, query: str, limit: int) -> list[dict]:
        """Autocomplete address candidates via Nominatim search.

        Args:
            query: Partial address the user is typing.
            limit: Max candidates.

        Returns:
            [{lat, lon, display}] ordered by Nominatim relevance.

        Raises:
            ExternalServiceError: Geocoder unreachable or erroring.
        """
        params = {
            "q": query,
            "format": "json",
            "limit": limit,
            "countrycodes": "ru",
            "accept-language": "ru",
        }
        try:
            resp = await self._http.get(
                self._config.OSM_NOMINATIM_URL, params=params
            )
            resp.raise_for_status()
            results = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalServiceError("Nominatim", exc) from exc

        return [
            {
                "lat": float(hit["lat"]),
                "lon": float(hit["lon"]),
                "display": hit["display_name"],
            }
            for hit in results
        ]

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

    async def lookup_addresses(self, osm_ids: list[str]) -> dict[str, str]:
        """Resolve POI addresses via Nominatim /lookup in one request.

        Args:
            osm_ids: Object ids in "N123" / "W123" / "R123" form.

        Returns:
            osm_id -> "street, number" (or bare street).

        Raises:
            ExternalServiceError: Nominatim unreachable or erroring.
        """
        if not osm_ids:
            return {}

        params = {
            "osm_ids": ",".join(osm_ids),
            "format": "json",
            "addressdetails": 1,
            "accept-language": "ru",
        }
        try:
            resp = await self._http.get(
                self._config.OSM_NOMINATIM_LOOKUP_URL, params=params
            )
            resp.raise_for_status()
            results = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalServiceError("Nominatim", exc) from exc

        addresses: dict[str, str] = {}
        for hit in results:
            key = hit["osm_type"][0].upper() + str(hit["osm_id"])
            address = self._format_nominatim_address(hit.get("address") or {})
            if address:
                addresses[key] = address
        return addresses

    @staticmethod
    def _format_nominatim_address(address: dict) -> str | None:
        """Build a short address from a Nominatim address dict.

        Args:
            address: Nominatim addressdetails block.

        Returns:
            "street, number", bare street, or None.
        """
        road = next(
            (
                address[key]
                for key in (
                    "road",
                    "pedestrian",
                    "street",
                    "square",
                    "place",
                    "footway",
                    "neighbourhood",
                )
                if address.get(key)
            ),
            None,
        )
        house = address.get("house_number")
        if road and house:
            return f"{road}, {house}"
        return road

    async def aclose(self) -> None:
        """Release the HTTP connection pool."""
        await self._http.aclose()
