"""Use case: real partner businesses near the user's address."""

import math

from app.core.settings import NICHE_OSM_TAGS, Settings
from app.domain.exceptions import ExternalServiceError, NotFoundError
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    GeoCacheRepository,
)
from app.schemas.nearby import NearbyOut, NearbyPlace


class NearbyService:
    """Geocode, search nearby, drop unnamed, sort by distance."""

    def __init__(
        self,
        config: Settings,
        geo_client: GeoSearchClient,
        catalog_repo: CatalogRepository,
        geo_cache_repo: GeoCacheRepository,
    ) -> None:
        """Wire settings, geo client and persistence.

        Args:
            config: Settings (radius, limit, cache TTL).
            geo_client: External geo provider client.
            catalog_repo: Niche catalog repository.
            geo_cache_repo: Cache of external API responses.
        """
        self._config = config
        self._geo_client = geo_client
        self._catalog_repo = catalog_repo
        self._geo_cache_repo = geo_cache_repo

    async def find_places(self, address: str, niche_slug: str) -> NearbyOut:
        """Find named businesses of the partner niche near the address.

        Args:
            address: Free-form address of the user's business.
            niche_slug: Partner niche slug (what we look for nearby).

        Returns:
            Resolved address and places sorted by distance.

        Raises:
            NotFoundError: Unknown niche or unresolvable address.
        """
        niche = await self._catalog_repo.find_niche(niche_slug)
        if niche is None:
            raise NotFoundError("niche", niche_slug)

        tags = NICHE_OSM_TAGS.get(niche_slug, [])
        geo = await self._geocode_cached(address)
        if geo is None:
            raise NotFoundError("address", address)

        elements = await self._overpass_cached(geo["lat"], geo["lon"], tags, niche_slug)
        places = self._to_places(elements, geo["lat"], geo["lon"], tags)
        places = await self._enrich_addresses(places)
        return NearbyOut(
            query=address,
            resolved_address=geo["display"],
            places=[place for _, place in places][: self._config.NEARBY_LIMIT],
        )

    async def _geocode_cached(self, address: str) -> dict | None:
        """Geocode with cache; misses and negatives both cached upstream.

        Args:
            address: Free-form address.

        Returns:
            dict (lat, lon, display) or None on geocoder miss.
        """
        cache_key = "geo:" + address.strip().lower()
        cached = await self._geo_cache_repo.get_payload(cache_key)
        if cached is not None:
            return cached or None

        geo = await self._geo_client.geocode(address)
        # Misses are cached too (empty-dict sentinel) to spare the API.
        await self._geo_cache_repo.put_payload(cache_key, geo or {})
        return geo

    async def _overpass_cached(
        self, lat: float, lon: float, tags: list[tuple[str, str]], niche_slug: str
    ) -> list[dict]:
        """Query Overpass with a rounded-coordinate cache key.

        Args:
            lat: Search centre latitude.
            lon: Search centre longitude.
            tags: OSM tags of the partner category.
            niche_slug: Niche slug (part of the cache key).

        Returns:
            Raw Overpass elements.
        """
        grid_lat, grid_lon = round(lat, 3), round(lon, 3)
        cache_key = f"ovp:{niche_slug}:{grid_lat}:{grid_lon}:{self._config.NEARBY_RADIUS_M}"

        cached = await self._geo_cache_repo.get_payload(cache_key)
        if cached is not None:
            return cached

        elements = await self._geo_client.find_places(
            lat, lon, tags, self._config.NEARBY_RADIUS_M
        )
        await self._geo_cache_repo.put_payload(cache_key, elements)
        return elements

    async def _lookup_cached(self, osm_ids: list[str]) -> dict[str, str]:
        """Address lookup with cache; provider failure degrades to empty.

        Args:
            osm_ids: OSM ids needing an address.

        Returns:
            osm_id -> short address for resolvable objects.
        """
        cache_key = "addr:" + ",".join(sorted(osm_ids))
        cached = await self._geo_cache_repo.get_payload(cache_key)
        if cached is not None:
            return cached

        try:
            found = await self._geo_client.lookup_addresses(osm_ids)
        except ExternalServiceError:
            # Addresses are an enhancement: a lookup outage must not
            # fail the whole nearby search.
            return {}
        await self._geo_cache_repo.put_payload(cache_key, found)
        return found

    async def _enrich_addresses(
        self, places: list[tuple[str, NearbyPlace]]
    ) -> list[tuple[str, NearbyPlace]]:
        """Fill missing place addresses via a single provider lookup.

        Args:
            places: (osm_id, place) pairs sorted by distance.

        Returns:
            Same pairs with addresses filled where resolvable.
        """
        missing = [osm_id for osm_id, place in places if not place.address]
        if not missing:
            return places

        found = await self._lookup_cached(missing)
        if not found:
            return places

        return [
            (
                osm_id,
                place.model_copy(update={"address": found[osm_id]})
                if osm_id in found
                else place,
            )
            for osm_id, place in places
        ]

    def _to_places(
        self,
        elements: list[dict],
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
    ) -> list[tuple[str, NearbyPlace]]:
        """Keep named elements matching the niche tags, sort by distance.

        Args:
            elements: Raw Overpass elements.
            lat: Centre latitude.
            lon: Centre longitude.
            tags: Category tags for the place label.

        Returns:
            (osm_id, NearbyPlace) pairs, nearest first.
        """
        places: list[tuple[str, NearbyPlace]] = []

        for element in elements:
            el_tags = element.get("tags") or {}
            name = el_tags.get("name")
            el_lat = element.get("lat") or element.get("center", {}).get("lat")
            el_lon = element.get("lon") or element.get("center", {}).get("lon")
            category = next(
                (f"{k}={v}" for k, v in tags if el_tags.get(k) == v), None
            )
            if not name or el_lat is None or el_lon is None or category is None:
                continue

            osm_id = str(element.get("type", "node"))[0].upper() + str(
                element.get("id", "")
            )
            places.append(
                (
                    osm_id,
                    NearbyPlace(
                        name=name,
                        category=category,
                        distance_m=self._haversine_m(
                            lat, lon, float(el_lat), float(el_lon)
                        ),
                        address=self._format_address(el_tags),
                    ),
                )
            )

        places.sort(key=lambda pair: pair[1].distance_m)
        return places

    @staticmethod
    def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
        """Distance between two coordinates in metres.

        Args:
            lat1: First point latitude.
            lon1: First point longitude.
            lat2: Second point latitude.
            lon2: Second point longitude.

        Returns:
            Distance in metres.
        """
        earth_r = 6_371_000
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return int(2 * earth_r * math.asin(math.sqrt(a)))

    @staticmethod
    def _format_address(tags: dict) -> str | None:
        """Build a short address from OSM addr:* tags.

        Args:
            tags: Overpass element tags.

        Returns:
            "Street, number", bare street, or None.
        """
        street = tags.get("addr:street")
        house = tags.get("addr:housenumber")
        if street and house:
            return f"{street}, {house}"
        return street
