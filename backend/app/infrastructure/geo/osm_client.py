"""OpenStreetMap client: Nominatim (geocoding) + Overpass (nearby search).

The public OSM endpoints are heavily rate-limited (Nominatim allows 1 rps
with a User-Agent), so the client stays thin: caching lives one level up,
in NearbyService via GeoCacheRepository. Overpass degrades frequently —
its instances are raced in parallel, the first success wins.
"""

import asyncio

import httpx

from app.core.settings import Settings
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.client import GeoSearchClient


class OsmClient(GeoSearchClient):
    """Async geo search over the public OSM APIs."""

    def __init__(
        self, config: Settings, http_client: httpx.AsyncClient | None = None
    ) -> None:
        """Create the HTTP client with required headers and timeouts.

        Args:
            config: Settings carrying provider URLs and the timeout.
            http_client: Pre-built client (test doubles inject transports);
                None creates the real one.
        """
        self._config = config
        self._http = http_client or httpx.AsyncClient(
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
        if not hit.get("lat") or not hit.get("lon"):
            raise ExternalServiceError("Nominatim", "malformed geocode hit")
        return {
            "lat": float(hit["lat"]),
            "lon": float(hit["lon"]),
            "display": hit.get("display_name", ""),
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
                "display": hit.get("display_name", ""),
            }
            for hit in results
            if hit.get("lat") and hit.get("lon")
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
        # Overpass timeout stays below the HTTP timeout, otherwise httpx
        # kills the request while the mirror is still working on the query.
        query = (
            f"[out:json][timeout:{self._config.OVERPASS_LIVE_TIMEOUT_S}];"
            f"({selectors});out center tags 30;"
        )
        return await self._race_overpass(query, self._config.GEO_TIMEOUT_SECONDS)

    async def fetch_pois(
        self, bbox: tuple[float, float, float, float], tags: list[tuple[str, str]]
    ) -> list[dict]:
        """Download every POI matching the tags inside the bbox.

        Args:
            bbox: Area as (south, west, north, east).
            tags: (key, value) OSM tag pairs of the niche.

        Returns:
            Normalised elements {lat, lon, osm_id, name, tags}.

        Raises:
            ExternalServiceError: Every Overpass mirror failed.
        """
        south, west, north, east = bbox
        selectors = "".join(
            f'nwr["{k}"="{v}"]({south},{west},{north},{east});'
            for k, v in tags
        )
        query = (
            f"[out:json][timeout:{self._config.OVERPASS_BULK_TIMEOUT_S}];"
            f"({selectors});out center tags;"
        )
        elements = await self._walk_overpass(query)
        return [
            {
                "lat": point[0],
                "lon": point[1],
                "osm_id": str(e.get("type", "node"))[0].upper()
                + str(e.get("id", "")),
                "name": (e.get("tags") or {}).get("name"),
                "tags": e.get("tags") or {},
            }
            for e in elements
            if (point := self._point(e)) is not None
        ]

    @staticmethod
    def _point(element: dict) -> tuple[float, float] | None:
        """Extract a (lat, lon) coordinate from an Overpass element.

        Args:
            element: Parsed element (node or way/relation center).

        Returns:
            Coordinate or None when the element carries no geometry.
        """
        if "lat" in element and "lon" in element:
            return (element["lat"], element["lon"])
        center = element.get("center")
        if center and "lat" in center and "lon" in center:
            return (center["lat"], center["lon"])
        return None

    async def _walk_overpass(self, query: str) -> list[dict]:
        """Try mirrors in order until one answers — bulk queries only.

        City-bbox downloads return tens of MB; racing them across every
        mirror multiplies both memory and volunteer bandwidth for no
        benefit, so bulk work walks mirrors sequentially. Small live
        queries keep racing — a dead mirror there costs user latency.

        Args:
            query: Overpass QL query text.

        Returns:
            Raw Overpass elements of the first working mirror.

        Raises:
            ExternalServiceError: Every mirror failed.
        """
        # The query's own timeout needs an HTTP timeout just as
        # generous, otherwise httpx cancels a working mirror.
        last_error: Exception | None = None
        for url in self._config.OSM_OVERPASS_URLS.split(","):
            try:
                return await self._query_overpass(
                    url.strip(),
                    query,
                    self._config.OVERPASS_BULK_HTTP_TIMEOUT_S,
                )
            except ExternalServiceError as exc:
                last_error = exc
        raise ExternalServiceError("Overpass", last_error)

    async def _race_overpass(self, query: str, http_timeout_s: float) -> list[dict]:
        """Race the same query across all mirrors — first success wins.

        Args:
            query: Overpass QL query text.
            http_timeout_s: Per-request timeout matching the query's own.

        Returns:
            Raw Overpass elements of the first answering mirror.

        Raises:
            ExternalServiceError: Every mirror failed.
        """
        # Mirrors degrade independently — race them and take the first
        # success instead of waiting out every dead instance in order.
        urls = [u.strip() for u in self._config.OSM_OVERPASS_URLS.split(",")]
        tasks = [
            asyncio.create_task(self._query_overpass(url, query, http_timeout_s))
            for url in urls
        ]
        last_error: Exception | None = None
        try:
            for future in asyncio.as_completed(tasks):
                try:
                    return await future
                except ExternalServiceError as exc:
                    last_error = exc
        finally:
            for task in tasks:
                task.cancel()

        if isinstance(last_error, ExternalServiceError):
            raise last_error
        raise ExternalServiceError("Overpass", last_error)

    async def _query_overpass(
        self, base_url: str, query: str, http_timeout_s: float
    ) -> list[dict]:
        """POST the query to one mirror; the `error` body counts as failure.

        Overpass answers 200 with {"error": ...} on bans and rejections —
        treating that as an empty result would hide real provider failures.

        Args:
            base_url: Overpass interpreter endpoint.
            query: Overpass QL query text.
            http_timeout_s: Per-request timeout (overrides the client's).

        Returns:
            Raw Overpass elements.

        Raises:
            ExternalServiceError: HTTP/parse failure or an error payload.
        """
        try:
            resp = await self._http.post(
                base_url, data={"data": query}, timeout=http_timeout_s
            )
            resp.raise_for_status()
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalServiceError("Overpass", exc) from exc

        if "error" in payload:
            raise ExternalServiceError("Overpass", payload["error"])
        return payload.get("elements", [])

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
            if not hit.get("osm_type") or hit.get("osm_id") is None:
                continue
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
