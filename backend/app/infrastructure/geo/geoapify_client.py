"""Geoapify client: geocoding, autocomplete and places — one provider.

Geoapify builds on OSM data, so its places carry the original OSM tags
in `datasource.raw` — `find_places` normalises them into the same
element shape OsmClient returns, and the service layer maps names,
addresses and contacts identically regardless of provider.
"""

import httpx

from app.core.settings import (
    GEOAPIFY_CELL_MAX_PAGES,
    GEOAPIFY_SUBDIVIDE_DEPTH,
    TAGSET_TO_GEOAPIFY,
    Settings,
)
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.client import GeoSearchClient


class GeoapifyClient(GeoSearchClient):
    """Async geo search over the Geoapify REST APIs."""

    def __init__(
        self, config: Settings, http_client: httpx.AsyncClient | None = None
    ) -> None:
        """Create the HTTP client with the configured timeout.

        Args:
            config: Settings carrying the API key and base URL.
            http_client: Pre-built client (test doubles inject
                transports); None creates the real one.
        """
        self._config = config
        self._http = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(config.GEO_TIMEOUT_SECONDS, connect=10.0),
        )

    async def geocode(self, address: str) -> dict | None:
        """Resolve an address via the Geoapify geocoding API.

        Args:
            address: Free-form address.

        Returns:
            dict (lat, lon, display) or None when the address misses.

        Raises:
            ExternalServiceError: Geocoder unreachable or erroring.
        """
        results = await self._geocode_get(
            "/v1/geocode/search", {"text": address, "limit": 1}
        )
        if not results:
            return None

        hit = results[0].get("properties") or {}
        if hit.get("lat") is None or hit.get("lon") is None:
            raise ExternalServiceError(
                "Geoapify", "geocode hit without geometry"
            )
        return {
            "lat": hit["lat"],
            "lon": hit["lon"],
            "display": hit.get("formatted", ""),
        }

    async def suggest(self, query: str, limit: int) -> list[dict]:
        """Autocomplete address candidates via Geoapify autocomplete.

        Args:
            query: Partial address the user is typing.
            limit: Max candidates.

        Returns:
            [{lat, lon, display}] ordered by provider relevance.

        Raises:
            ExternalServiceError: Geocoder unreachable or erroring.
        """
        results = await self._geocode_get(
            "/v1/geocode/autocomplete", {"text": query, "limit": limit}
        )
        return [
            {
                "lat": props["lat"],
                "lon": props["lon"],
                "display": props.get("formatted", ""),
            }
            for hit in results
            if (props := hit.get("properties") or {}).get("lat") is not None
            and props.get("lon") is not None
        ]

    async def find_places(
        self,
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
        radius_m: int,
    ) -> list[dict]:
        """Query the Places API for named businesses near the point.

        OSM tags translate to Geoapify categories via the niche map;
        response features are normalised into Overpass-shaped elements
        (raw OSM tags in `datasource.raw` keep addr/contact tags).

        Args:
            lat: Latitude of the search centre.
            lon: Longitude of the search centre.
            tags: (key, value) OSM tag pairs of the category.
            radius_m: Search radius in metres.

        Returns:
            Overpass-shaped elements with tags and coordinates.

        Raises:
            ExternalServiceError: No category mapping or the API failed.
        """
        categories = TAGSET_TO_GEOAPIFY.get(frozenset(tags), [])
        if not categories:
            raise ExternalServiceError(
                "Geoapify", f"no category mapping for {tags}"
            )

        params = {
            "categories": ",".join(categories),
            "filter": f"circle:{lon},{lat},{radius_m}",
            "limit": 500,
            "lang": "ru",
            "apiKey": self._config.GEOAPIFY_API_KEY,
        }
        try:
            resp = await self._http.get(
                f"{self._config.GEOAPIFY_BASE_URL}/v2/places", params=params
            )
            resp.raise_for_status()
            payload = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalServiceError("Geoapify", exc) from exc

        return [self._to_element(f) for f in payload.get("features", [])]

    async def fetch_pois(
        self, bbox: tuple[float, float, float, float], tags: list[tuple[str, str]]
    ) -> list[dict]:
        """Download every POI matching the tags inside the bbox.

        The Places API caps a page at 500 and — per its docs — paging is
        not exhaustive retrieval: dense categories silently truncate at
        a page boundary. A truncated-looking result subdivides the bbox
        into quadrants recursively until each cell pages dry.

        Args:
            bbox: Area as (south, west, north, east).
            tags: (key, value) OSM tag pairs of the niche.

        Returns:
            Normalised elements {lat, lon, osm_id, name, tags}.

        Raises:
            ExternalServiceError: No category mapping or the API failed.
        """
        categories = TAGSET_TO_GEOAPIFY.get(frozenset(tags), [])
        if not categories:
            raise ExternalServiceError(
                "Geoapify", f"no category mapping for {tags}"
            )

        seen: set[str] = set()
        return await self._fetch_rect(bbox, categories, seen, depth=0)

    async def _fetch_rect(
        self,
        bbox: tuple[float, float, float, float],
        categories: list[str],
        seen: set[str],
        depth: int,
    ) -> list[dict]:
        """Page one rect; subdivide into quadrants when it truncates.

        Args:
            bbox: Cell bounds (south, west, north, east).
            categories: Geoapify category ids.
            seen: osm_ids already collected (dedupe across cells).
            depth: Subdivision depth, capped to bound requests.

        Returns:
            POI elements found inside the cell.

        Raises:
            ExternalServiceError: The places endpoint failed.
        """
        south, west, north, east = bbox
        elements: list[dict] = []
        total_features = 0
        for page in range(GEOAPIFY_CELL_MAX_PAGES):
            params = {
                "categories": ",".join(categories),
                "filter": f"rect:{west},{south},{east},{north}",
                "limit": 500,
                "offset": page * 500,
                "lang": "ru",
                "apiKey": self._config.GEOAPIFY_API_KEY,
            }
            try:
                resp = await self._http.get(
                    f"{self._config.GEOAPIFY_BASE_URL}/v2/places",
                    params=params,
                )
                resp.raise_for_status()
                features = resp.json().get("features", [])
            except (httpx.HTTPError, ValueError) as exc:
                raise ExternalServiceError("Geoapify", exc) from exc

            total_features += len(features)
            for feature in features:
                poi = self._to_poi(feature)
                if poi is not None and poi["osm_id"] not in seen:
                    seen.add(poi["osm_id"])
                    elements.append(poi)
            if len(features) < 500:
                break

        # A page-boundary stop smells like the silent cap — subdivide.
        if (
            total_features
            and total_features % 500 == 0
            and depth < GEOAPIFY_SUBDIVIDE_DEPTH
        ):
            lat_mid, lon_mid = (south + north) / 2, (west + east) / 2
            cells = [
                (south, west, lat_mid, lon_mid),
                (south, lon_mid, lat_mid, east),
                (lat_mid, west, north, lon_mid),
                (lat_mid, lon_mid, north, east),
            ]
            for cell in cells:
                elements.extend(
                    await self._fetch_rect(cell, categories, seen, depth + 1)
                )
        return elements

    async def lookup_addresses(self, _osm_ids: list[str]) -> dict[str, str]:
        """Geoapify has no OSM-id lookup — the chain falls through.

        Args:
            _osm_ids: Unused — the provider can't resolve OSM ids.

        Raises:
            ExternalServiceError: Always — hands off to the next client.
        """
        raise ExternalServiceError(
            "Geoapify", "OSM-id lookup unsupported by provider"
        )

    async def _geocode_get(self, path: str, params: dict) -> list[dict]:
        """GET a geocoding endpoint restricted to Russia, return features.

        Args:
            path: Geoapify endpoint path.
            params: Query params (apiKey and RU filter appended here).

        Returns:
            GeoJSON features.

        Raises:
            ExternalServiceError: HTTP/parse failure.
        """
        try:
            resp = await self._http.get(
                f"{self._config.GEOAPIFY_BASE_URL}{path}",
                params={
                    **params,
                    "filter": "countrycode:ru",
                    "lang": "ru",
                    "apiKey": self._config.GEOAPIFY_API_KEY,
                },
            )
            resp.raise_for_status()
            return resp.json().get("features", [])
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalServiceError("Geoapify", exc) from exc

    @staticmethod
    def _to_element(feature: dict) -> dict:
        """Normalise a GeoJSON feature into an Overpass-shaped element.

        Args:
            feature: Geoapify places feature.

        Returns:
            {type, id, lat, lon, tags} — tags hold the raw OSM set.
        """
        props = feature.get("properties", {})
        raw = GeoapifyClient._tags_of(feature)
        osm_type = str(raw.get("osm_type") or "node")
        osm_id = str(raw.get("osm_id") or props.get("place_id") or "")
        return {
            "type": {
                "n": "node",
                "w": "way",
                "r": "relation",
            }.get(osm_type, osm_type),
            "id": osm_id,
            "lat": props.get("lat"),
            "lon": props.get("lon"),
            "tags": raw,
        }

    @staticmethod
    def _to_poi(feature: dict) -> dict | None:
        """Normalise a feature into the fetch_pois element shape.

        Geoapify delivers lat/lon in properties and the OSM identity in
        datasource.raw; `name` occasionally arrives numeric, and
        address fields come flattened (street/housenumber), so the
        raw set is normalised into addr:* — downstream code reads one
        OSM shape regardless of provider.

        Args:
            feature: Geoapify places feature.

        Returns:
            {lat, lon, osm_id, name, tags} for POI-table storage,
            or None when the feature carries no geometry.
        """
        props = feature.get("properties", {})
        lat, lon = props.get("lat"), props.get("lon")
        if lat is None or lon is None:
            return None

        raw = GeoapifyClient._tags_of(feature)
        osm_type = str(raw.get("osm_type") or "n")
        osm_id = str(raw.get("osm_id") or props.get("place_id") or "")
        name = raw.get("name") or props.get("name")
        return {
            "lat": float(lat),
            "lon": float(lon),
            "osm_id": osm_type[0].upper() + osm_id,
            "name": str(name) if name is not None else None,
            "tags": raw,
        }

    @staticmethod
    def _tags_of(feature: dict) -> dict:
        """Raw tag set of the feature with addr:* keys normalised.

        Geoapify flattens addresses into street/housenumber/city instead
        of the OSM addr:* form — map the aliases so local POI rows and
        Overpass elements read identically downstream.

        Args:
            feature: Geoapify places feature.

        Returns:
            Tag dict (OSM-shaped) safe for niche/address/contact reads.
        """
        props = feature.get("properties", {})
        raw = dict((props.get("datasource") or {}).get("raw") or {})
        aliases = {
            "street": "addr:street",
            "housenumber": "addr:housenumber",
            "city": "addr:city",
            "postcode": "addr:postcode",
        }
        for flat, canonical in aliases.items():
            if raw.get(flat) is not None and canonical not in raw:
                raw[canonical] = str(raw[flat])
        if raw.get("name") is not None:
            raw["name"] = str(raw["name"])
        return raw

    async def aclose(self) -> None:
        """Release the HTTP connection pool."""
        await self._http.aclose()
