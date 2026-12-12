"""Use case: real partner businesses near the user's address."""

import logging
import math
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status

from app.core.settings import NICHE_OSM_TAGS, OSM_CONTACT_TAGS, Settings
from app.infrastructure.cache.client import GeoCacheStore
from app.infrastructure.cache.exceptions import CacheError
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.geo.exceptions import GeoProviderError
from app.infrastructure.persistence.models import NichePoi
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    PoiRepository,
)
from app.schemas.nearby import (
    AddressSuggestion,
    NearbyOut,
    NearbyPlace,
    SuggestOut,
)

# OSM tag aliases carrying each public contact channel live in settings
# (OSM_CONTACT_TAGS) — constants belong in one approved module.

logger = logging.getLogger(__name__)


class NearbyService:
    """Geocode, search nearby, drop unnamed, sort by distance."""

    def __init__(
        self,
        config: Settings,
        geo_client: GeoSearchClient,
        catalog_repo: CatalogRepository,
        geo_cache: GeoCacheStore,
        poi_repo: PoiRepository,
    ) -> None:
        """Wire settings, geo client and persistence.

        Args:
            config: Settings (radius, limit, cache TTL).
            geo_client: External geo provider client.
            catalog_repo: Niche catalog repository.
            geo_cache: Response cache of external API calls (Redis).
            poi_repo: Locally stored POIs (nightly download) — the
                fast path inside covered cities.
        """
        self._config = config
        self._geo_client = geo_client
        self._catalog_repo = catalog_repo
        self._geo_cache = geo_cache
        self._poi_repo = poi_repo

    async def suggest_addresses(self, query: str) -> SuggestOut:
        """Autocomplete address candidates for the wizard input.

        Args:
            query: Partial address the user is typing.

        Returns:
            Ordered candidates, empty list on no match.
        """
        cache_key = "sug:" + query.strip().lower()
        cached = await self._cache_get(cache_key)
        if cached is not None:
            return SuggestOut(
                query=query,
                suggestions=[AddressSuggestion(**hit) for hit in cached],
            )

        try:
            hits = await self._geo_client.suggest(
                query, self._config.OSM_SUGGEST_LIMIT
            )
        except GeoProviderError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"geo request failed: {exc}") from exc
        await self._cache_put(cache_key, hits)
        return SuggestOut(
            query=query,
            suggestions=[AddressSuggestion(**hit) for hit in hits],
        )

    async def find_places(self, address: str, niche_slug: str) -> NearbyOut:
        """Find named businesses of the partner niche near the address.

        Args:
            address: Free-form address of the user's business.
            niche_slug: Partner niche slug (what we look for nearby).

        Returns:
            Resolved address and places sorted by distance.

        Raises:
            HTTPException: Unknown niche or unresolvable address.
        """
        await self._niche_tags(niche_slug)
        geo = await self._geocode_cached(address)
        if geo is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: address {address}")
        return await self.find_places_at(
            geo["lat"], geo["lon"], geo["display"], niche_slug, query=address
        )

    async def find_places_at(
        self,
        lat: float,
        lon: float,
        display: str,
        niche_slug: str,
        query: str | None = None,
    ) -> NearbyOut:
        """Find businesses near a point already picked via autocomplete.

        Args:
            lat: Latitude chosen from suggestions.
            lon: Longitude chosen from suggestions.
            display: Human-readable address of the point.
            niche_slug: Partner niche slug.
            query: Original free-form query (echoed in the response).

        Returns:
            Resolved address and places sorted by distance.

        Raises:
            HTTPException: Unknown niche.
        """
        tags = await self._niche_tags(niche_slug)

        local = await self._local_places(lat, lon, niche_slug, tags)
        if local is not None:
            places = local
        else:
            elements = await self._overpass_cached(lat, lon, tags, niche_slug)
            places = self._to_places(elements, lat, lon, tags)
            places = await self._enrich_addresses(places)
        return NearbyOut(
            query=query or display,
            resolved_address=display,
            places=[place for _, place in places][: self._config.NEARBY_LIMIT],
        )

    async def _local_places(
        self,
        lat: float,
        lon: float,
        niche_slug: str,
        tags: list[tuple[str, str]],
    ) -> list[tuple[str, NearbyPlace]] | None:
        """Answer from the nightly POI table when the point is covered.

        Cities the collection job downloads (COLOCATION_CITIES) hold full
        OSM elements — names, addresses, contacts — so the nearby search
        becomes a SQL query with no external dependency. Outside covered
        bboxes, while a niche's set is still empty (job hasn't run), or
        while it holds only legacy bare-coordinate rows, the caller falls
        back to the live Overpass path.

        Args:
            lat: Centre latitude.
            lon: Centre longitude.
            niche_slug: Partner niche slug.
            tags: Category tags for the place label.

        Returns:
            (osm_id, NearbyPlace) pairs sorted by distance, or None when
            the point is not covered and Overpass should answer.
        """
        city = next(
            (
                key
                for key, (s, w, n, e) in self._config.COLOCATION_CITIES.items()
                if s <= lat <= n and w <= lon <= e
            ),
            None,
        )
        if (
            city is None
            or await self._poi_repo.count_pois(
                niche_slug, city, named_only=True
            )
            == 0
        ):
            return None

        # niche_pois has no expiry of its own — when the refresh job
        # stalls, silently serving aged data forever is worse than
        # paying a provider call; past the stale window fall through.
        freshest = await self._poi_repo.freshest_fetched_at(niche_slug, city)
        if freshest is None:
            return None
        if freshest.tzinfo is None:
            freshest = freshest.replace(tzinfo=UTC)
        age = datetime.now(UTC) - freshest
        if age > timedelta(hours=self._config.POI_LOCAL_TTL_HOURS):
            return None

        rows = await self._poi_repo.find_pois_near(
            niche_slug, city, lat, lon, self._config.NEARBY_RADIUS_M
        )
        places = [
            (row.osm_id, place)
            for row in rows
            if row.osm_id
            and (
                place := self._row_to_place(row, lat, lon, tags)
            )
            is not None
            and place.distance_m <= self._config.NEARBY_RADIUS_M
        ]
        places.sort(key=lambda pair: pair[1].distance_m)
        return places

    def _row_to_place(
        self, row: NichePoi, lat: float, lon: float, tags: list[tuple[str, str]]
    ) -> NearbyPlace | None:
        """Map a stored POI row to a place card.

        Args:
            row: NichePoi carrying name and OSM tags.
            lat: Centre latitude.
            lon: Centre longitude.
            tags: Category tags for the place label.

        Returns:
            NearbyPlace, or None when the row's tags match no category
            (shouldn't happen — the download used the same tag set).
        """
        el_tags = row.tags or {}
        category = next(
            (f"{k}={v}" for k, v in tags if el_tags.get(k) == v), None
        )
        if category is None:
            return None
        return NearbyPlace(
            name=row.name or "",
            category=category,
            distance_m=self._haversine_m(lat, lon, row.lat, row.lon),
            address=self._format_address(el_tags),
            **self._extract_contacts(el_tags),
        )

    async def _niche_tags(self, niche_slug: str) -> list[tuple[str, str]]:
        """Resolve the niche's OSM tag set or raise 404 before any IO.

        Args:
            niche_slug: Partner niche slug.

        Returns:
            (key, value) OSM tag pairs of the niche.

        Raises:
            HTTPException: Unknown niche.
        """
        niche = await self._catalog_repo.find_niche(niche_slug)
        if niche is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: niche {niche_slug}")
        return NICHE_OSM_TAGS.get(niche_slug, [])

    async def _geocode_cached(self, address: str) -> dict | None:
        """Geocode with cache; misses and negatives both cached upstream.

        Args:
            address: Free-form address.

        Returns:
            dict (lat, lon, display) or None on geocoder miss.
        """
        cache_key = "geo:" + address.strip().lower()
        cached = await self._cache_get(cache_key)
        if cached is not None:
            return cached or None

        try:
            geo = await self._geo_client.geocode(address)
        except GeoProviderError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"geo request failed: {exc}") from exc
        # Misses are cached too (empty-dict sentinel) to spare the API.
        await self._cache_put(cache_key, geo or {})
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

        Raises:
            HTTPException: Every mirror failed and no stale cache
                exists for this point.
        """
        grid_lat, grid_lon = round(lat, 3), round(lon, 3)
        cache_key = f"ovp:{niche_slug}:{grid_lat}:{grid_lon}:{self._config.NEARBY_RADIUS_M}"

        cached = await self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            elements = await self._geo_client.find_places(
                lat, lon, tags, self._config.NEARBY_RADIUS_M
            )
        except GeoProviderError as exc:
            # All mirrors are down — an aged answer beats an error page.
            stale = await self._cache_get_stale(cache_key)
            if stale is not None:
                return stale
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"geo request failed: {exc}") from exc

        await self._cache_put(cache_key, elements)
        return elements

    async def _lookup_cached(self, osm_ids: list[str]) -> dict[str, str]:
        """Address lookup with cache; provider failure degrades to empty.

        Args:
            osm_ids: OSM ids needing an address.

        Returns:
            osm_id -> short address for resolvable objects.
        """
        cache_key = "addr:" + ",".join(sorted(osm_ids))
        cached = await self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            found = await self._geo_client.lookup_addresses(osm_ids)
        except GeoProviderError:
            # Addresses are an enhancement: a lookup outage must not
            # fail the whole nearby search.
            return {}
        await self._cache_put(cache_key, found)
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

    async def _cache_get(self, cache_key: str) -> Any | None:
        """Read a fresh cache entry; a cache outage is a plain miss.

        Args:
            cache_key: Normalized request key.

        Returns:
            Cached payload or None on miss or cache outage.
        """
        try:
            return await self._geo_cache.get_payload(cache_key)
        except CacheError:
            logger.warning("geo cache read failed, treating as miss")
            return None

    async def _cache_get_stale(self, cache_key: str) -> Any | None:
        """Read an aged entry for degraded mode; outage means no fallback.

        Args:
            cache_key: Normalized request key.

        Returns:
            Cached payload or None on miss or cache outage.
        """
        try:
            return await self._geo_cache.get_payload_stale(cache_key)
        except CacheError:
            logger.warning("geo cache stale read failed")
            return None

    async def _cache_put(self, cache_key: str, payload: Any) -> None:
        """Best-effort cache write — a failed store never fails a request.

        Args:
            cache_key: Normalized request key.
            payload: Provider response to cache.
        """
        try:
            await self._geo_cache.put_payload(cache_key, payload)
        except CacheError:
            logger.warning("geo cache write failed")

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
                        **self._extract_contacts(el_tags),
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
    def _extract_contacts(tags: dict) -> dict:
        """Pull public contact channels off the element's OSM tags.

        Args:
            tags: Overpass element tags.

        Returns:
            {phone?, website?, email?, telegram?, instagram?} — only
            channels actually present on the object.
        """
        contacts = {}
        for channel, aliases in OSM_CONTACT_TAGS.items():
            value = next((tags[a] for a in aliases if tags.get(a)), None)
            if value:
                contacts[channel] = value
        return contacts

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
