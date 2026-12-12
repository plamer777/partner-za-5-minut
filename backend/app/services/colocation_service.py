"""Measured co-location of niche pairs via the geo provider chain.

For each catalog pair (from → to) the service answers: "in what share of
cases does a from-business have a to-business within RADIUS m?" — an
objective proxy for shared foot traffic.

The service downloads each niche's POIs once per city through the
geo client (Geoapify first, OSM mirrors behind it), stores them in
`niche_pois` and lets Postgres count adjacency with an index-assisted
bounding-box prefilter — nothing large is held in memory and raw
points stay reusable for re-runs.

Collected per city by the scheduled Celery task; catalog scores fall
back to curated values when no measurement exists.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status

from app.core.settings import NICHE_OSM_TAGS, Settings
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.geo.exceptions import GeoProviderError
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
    PoiRepository,
)

logger = logging.getLogger(__name__)


class ColocationService:
    """Collects and serves measured niche-pair adjacency from geo data."""

    def __init__(
        self,
        *,
        config: Settings,
        catalog_repo: CatalogRepository,
        colocation_repo: ColocationRepository,
        poi_repo: PoiRepository,
        geo_client: GeoSearchClient,
    ) -> None:
        """Wire repositories, settings and the geo provider.

        Args:
            config: App settings (cities, radius, retry policy).
            catalog_repo: Source of synergy pairs to measure.
            colocation_repo: Storage of measurements.
            poi_repo: Storage and matching of raw POI coordinates.
            geo_client: Provider chain behind `fetch_pois`.
        """
        self._config = config
        self._catalog_repo = catalog_repo
        self._colocation_repo = colocation_repo
        self._poi_repo = poi_repo
        self._geo_client = geo_client

    async def is_stale(self) -> bool:
        """Tell whether measurements are missing or past their TTL.

        Returns:
            True when the freshest row is absent or older than
            COLOCATION_STALE_HOURS.
        """
        freshest = await self._colocation_repo.freshest()
        if freshest is None:
            return True

        if freshest.tzinfo is None:
            freshest = freshest.replace(tzinfo=UTC)
        age = datetime.now(UTC) - freshest
        return age > timedelta(hours=self._config.COLOCATION_STALE_HOURS)

    async def refresh(self) -> int:
        """Measure every catalog pair in every city and persist results.

        Downloads each niche's POIs once per city, stores them, then
        counts pair adjacency via SQL.

        Returns:
            Count of stored measurements.
        """
        pairs = await self._catalog_repo.list_all_fits()
        pairs_by_from = self._group_pairs(pairs)
        slugs = set(pairs_by_from)
        for to_slugs in pairs_by_from.values():
            slugs.update(to_slugs)

        written = 0
        for city, bbox in self._config.COLOCATION_CITIES.items():
            await self._download_city_pois(city, slugs, bbox)

            for from_slug, to_slugs in pairs_by_from.items():
                total = await self._poi_repo.count_pois(from_slug, city)
                if total == 0:
                    continue

                for to_slug in to_slugs:
                    # An empty target set is "no data", not a zero measurement.
                    if await self._poi_repo.count_pois(to_slug, city) == 0:
                        continue

                    near = await self._poi_repo.count_adjacent(
                        from_slug,
                        to_slug,
                        city,
                        self._config.COLOCATION_RADIUS_M,
                    )
                    await self._colocation_repo.upsert(
                        from_slug, to_slug, city, total, near
                    )
                    written += 1
                    logger.info(
                        "colocation %s->%s %s: %s/%s",
                        from_slug, to_slug, city, near, total,
                    )

        return written

    def _group_pairs(self, pairs: list) -> dict[str, list[str]]:
        """Collapse pair rows into from_slug → tagged to_slugs.

        Args:
            pairs: (fit, from_slug, to_slug) tuples of the catalog.

        Returns:
            from_slug → to_slugs where both sides have OSM tags.
        """
        grouped: dict[str, list[str]] = {}
        for _fit, from_slug, to_slug in pairs:
            if from_slug not in NICHE_OSM_TAGS or to_slug not in NICHE_OSM_TAGS:
                continue
            grouped.setdefault(from_slug, []).append(to_slug)
        return grouped

    async def _download_city_pois(
        self, city: str, slugs: set[str], bbox: tuple
    ) -> None:
        """Refresh the stored POI set of every needed niche in a city.

        Args:
            city: City key (row marker).
            slugs: Niche slugs participating in catalog pairs.
            bbox: City bbox (s, w, n, e).
        """
        for slug in sorted(slugs):
            elements = await self._fetch_pois(slug, bbox)
            if not elements:
                # Every provider answered empty — keep the previous set:
                # a transient outage must not wipe a working download.
                logger.warning(
                    "poi %s %s: providers returned empty, keeping stale",
                    slug, city,
                )
                continue

            matching = [
                e for e in elements if self._matches_niche(e, slug)
            ]
            stored = await self._poi_repo.replace_pois(city, slug, matching)
            logger.info(
                "poi %s %s: %s points (%s fetched)",
                slug, city, stored, len(elements),
            )
            await asyncio.sleep(self._config.COLOCATION_REQUEST_PAUSE_S)

    @staticmethod
    def _matches_niche(element: dict, slug: str) -> bool:
        """Check a fetched element actually belongs to the niche.

        Provider categories are broader than niche tag sets (Geoapify's
        service.beauty covers tattoo parlours, not only hairdressers) —
        rows outside the tag set would inflate adjacency denominators
        and the local-search gate while never being displayed.

        Args:
            element: Fetched element carrying `tags`.
            slug: Niche slug (mapped via NICHE_OSM_TAGS).

        Returns:
            True when at least one niche tag matches the element.
        """
        el_tags = element.get("tags") or {}
        return any(
            el_tags.get(key) == value
            for key, value in NICHE_OSM_TAGS[slug]
        )

    async def _fetch_pois(self, slug: str, bbox: tuple) -> list[dict]:
        """Fetch all POIs of a niche inside the bbox via the provider.

        Full elements (not bare coordinates) let the same download power
        the local nearby search: names, addresses and contacts live in
        the tags, so no second provider call is needed at runtime.
        Retries sit at the service level: a provider outage mid-refresh
        waits out the backoff and tries again.

        Args:
            slug: Niche slug (mapped via NICHE_OSM_TAGS).
            bbox: City bbox (s, w, n, e).

        Returns:
            Element dicts {lat, lon, osm_id, name, tags}.

        Raises:
            HTTPException: All provider attempts exhausted.
        """
        attempts = self._config.COLOCATION_QUERY_ATTEMPTS
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                return await self._geo_client.fetch_pois(
                    bbox, NICHE_OSM_TAGS[slug]
                )
            except GeoProviderError as exc:
                last_error = exc
                if attempt < attempts - 1:
                    await asyncio.sleep(self._config.COLOCATION_RETRY_PAUSE_S)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"GeoChain request failed: {last_error}")
