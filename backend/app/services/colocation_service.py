"""Measured co-location of niche pairs via OpenStreetMap Overpass.

For each catalog pair (from → to) the service answers: "in what share of
cases does a from-business have a to-business within RADIUS m?" — an
objective proxy for shared foot traffic. Collected per city by the
scheduled Celery task; catalog scores fall back to curated values when
no measurement exists.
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
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        """Wire repositories, settings and an optional injected client.

        Args:
            config: App settings (cities, radius, retry policy, mirrors).
            catalog_repo: Source of synergy pairs to measure.
            colocation_repo: Storage of measurements.
            http_client: Async HTTP client override (tests).
        """
        self._config = config
        self._catalog_repo = catalog_repo
        self._colocation_repo = colocation_repo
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

        Returns:
            Count of stored measurements.
        """
        pairs = await self._catalog_repo.list_all_fits()
        cities = self._config.COLOCATION_CITIES
        written = 0

        for city, bbox in cities.items():
            totals: dict[str, int] = {}
            for _fit, from_slug, to_slug in pairs:
                if (
                    from_slug not in NICHE_OSM_TAGS
                    or to_slug not in NICHE_OSM_TAGS
                ):
                    continue

                if from_slug not in totals:
                    totals[from_slug] = await self._count_all(from_slug, bbox)
                    await asyncio.sleep(self._config.COLOCATION_REQUEST_PAUSE_S)

                total = totals[from_slug]
                if total == 0:
                    continue

                near = await self._count_near(from_slug, to_slug, bbox)
                await self._colocation_repo.upsert(
                    from_slug, to_slug, city, total, near
                )
                written += 1
                logger.info(
                    "colocation %s->%s %s: %s/%s", from_slug, to_slug, city, near, total
                )
                await asyncio.sleep(self._config.COLOCATION_REQUEST_PAUSE_S)

        return written

    async def _count_all(self, slug: str, bbox: tuple) -> int:
        """Count all POIs of a niche inside the city bbox.

        Args:
            slug: Niche slug (mapped via NICHE_OSM_TAGS).
            bbox: City bbox (s, w, n, e).

        Returns:
            Element count reported by Overpass `out count`.
        """
        query = (
            f"[out:json][timeout:120];({self._tag_filter(slug, bbox)});out count;"
        )
        elements = await self._overpass(query)
        return int(elements[0]["tags"]["total"]) if elements else 0

    async def _count_near(self, from_slug: str, to_slug: str, bbox: tuple) -> int:
        """Count from-POIs having at least one to-POI within the radius.

        Args:
            from_slug: Source niche slug.
            to_slug: Partner niche slug.
            bbox: City bbox (s, w, n, e).

        Returns:
            Element count reported by Overpass `out count`.
        """
        query = (
            "[out:json][timeout:120];"
            f"({self._tag_filter(from_slug, bbox)})->.src;"
            f"({self._tag_filter(to_slug, bbox)})->.dst;"
            f"nwr.src(around.dst:{self._config.COLOCATION_RADIUS_M});"
            "out count;"
        )
        elements = await self._overpass(query)
        return int(elements[0]["tags"]["total"]) if elements else 0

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
