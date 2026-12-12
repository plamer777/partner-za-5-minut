"""Measured co-location of niche pairs via OpenStreetMap Overpass.

For each catalog pair (from → to) the service answers: "in what share of
cases does a from-business have a to-business within RADIUS m?" — an
objective proxy for shared foot traffic.

Queries are deliberately cheap: heavy `around` counts over a whole-city
bbox exhaust the public mirrors' rate limits in minutes. Instead the
service downloads each niche's POI coordinates once per city
(`out center`), stores them in `niche_pois` and lets Postgres count
adjacency with an index-assisted bounding-box prefilter — nothing large
is held in memory and raw points stay reusable for re-runs.

Collected per city by the scheduled Celery task; catalog scores fall
back to curated values when no measurement exists.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import httpx

from app.core.settings import NICHE_OSM_TAGS, Settings
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
    PoiRepository,
)

logger = logging.getLogger(__name__)


class ColocationService:
    """Collects and serves measured niche-pair adjacency from OSM."""

    def __init__(
        self,
        *,
        config: Settings,
        catalog_repo: CatalogRepository,
        colocation_repo: ColocationRepository,
        poi_repo: PoiRepository,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        """Wire repositories, settings and an optional injected client.

        Args:
            config: App settings (cities, radius, retry policy, mirrors).
            catalog_repo: Source of synergy pairs to measure.
            colocation_repo: Storage of measurements.
            poi_repo: Storage and matching of raw POI coordinates.
            http_client: Async HTTP client override (tests).
        """
        self._config = config
        self._catalog_repo = catalog_repo
        self._colocation_repo = colocation_repo
        self._poi_repo = poi_repo
        self._http = http_client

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
            stored = await self._poi_repo.replace_pois(city, slug, elements)
            logger.info("poi %s %s: %s points", slug, city, stored)
            await asyncio.sleep(self._config.COLOCATION_REQUEST_PAUSE_S)

    async def _fetch_pois(self, slug: str, bbox: tuple) -> list[dict]:
        """Fetch all POIs of a niche inside the bbox — tags included.

        Full elements (not bare coordinates) let the same download power
        the local nearby search: names, addresses and contacts live in
        OSM tags, so no second provider call is needed at runtime.

        Args:
            slug: Niche slug (mapped via NICHE_OSM_TAGS).
            bbox: City bbox (s, w, n, e).

        Returns:
            Element dicts {lat, lon, osm_id, name, tags}; ways/relations
            resolve via `out center`.
        """
        query = (
            f"[out:json][timeout:120];({self._tag_filter(slug, bbox)});"
            "out center tags;"
        )
        elements = await self._overpass(query)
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

    async def _overpass(self, query: str) -> list[dict]:
        """Run an Overpass query across mirrors with retry/backoff.

        Args:
            query: Overpass QL source.

        Returns:
            Parsed `elements` list.

        Raises:
            ExternalServiceError: All mirrors failed on all attempts.
        """
        urls = [u.strip() for u in self._config.OSM_OVERPASS_URLS.split(",")]
        attempts = self._config.COLOCATION_QUERY_ATTEMPTS
        last_error: Exception | None = None

        for attempt in range(attempts):
            for url in urls:
                try:
                    return await self._query_mirror(url, query)
                except (httpx.HTTPError, ValueError, KeyError) as exc:
                    last_error = exc
                    continue
            if attempt < attempts - 1:
                await asyncio.sleep(self._config.COLOCATION_RETRY_PAUSE_S)

        raise ExternalServiceError("overpass", last_error)

    async def _query_mirror(self, url: str, query: str) -> list[dict]:
        """POST the query to one mirror.

        Args:
            url: Mirror endpoint.
            query: Overpass QL source.

        Returns:
            Parsed `elements` list.
        """
        if self._http is not None:
            response = await self._http.post(
                url,
                content=f"data={query}",
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "User-Agent": self._config.OSM_USER_AGENT,
                },
            )
        else:
            async with httpx.AsyncClient(
                timeout=self._config.GEO_TIMEOUT_SECONDS * 6
            ) as client:
                response = await client.post(
                    url,
                    content=f"data={query}",
                    headers={
                        "Content-Type": "application/x-www-form-urlencoded",
                        "User-Agent": self._config.OSM_USER_AGENT,
                    },
                )

        response.raise_for_status()
        return response.json()["elements"]

    @staticmethod
    def _tag_filter(slug: str, bbox: tuple) -> str:
        """Render OSM tag selectors for a niche inside a bbox.

        Args:
            slug: Niche slug (mapped via NICHE_OSM_TAGS).
            bbox: City bbox (s, w, n, e).

        Returns:
            Overpass selector union string.
        """
        box = f"({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]})"
        return "".join(
            f'nwr["{k}"="{v}"]{box};' for k, v in NICHE_OSM_TAGS[slug]
        )
