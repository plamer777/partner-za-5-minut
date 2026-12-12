"""Repository over the downloaded OSM POI coordinates."""

import math
from datetime import datetime

from sqlalchemy import delete, func, text
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.settings import LAT_DEGREES_PER_M
from app.infrastructure.persistence.exceptions import commit_or_raise
from app.infrastructure.persistence.models import NichePoi, utcnow


class PoiRepository:
    """Stores raw niche POIs and matches them inside a radius."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Open async session of the request/operation.
        """
        self._session = session

    async def replace_pois(
        self, city: str, niche_slug: str, elements: list[dict]
    ) -> int:
        """Swap the stored POI set of a niche+city for a fresh download.

        Args:
            city: City the points were fetched for.
            niche_slug: Niche the points belong to.
            elements: POI dicts {lat, lon, osm_id, name, tags}.

        Returns:
            Count of stored points.
        """
        await self._session.exec(
            delete(NichePoi).where(
                NichePoi.niche_slug == niche_slug, NichePoi.city == city
            )
        )

        seen: set[str] = set()
        rows = []
        for element in elements:
            # Paged/bbox downloads can hand the same object twice —
            # a duplicated osm_id would double-count adjacency too.
            osm_id = element.get("osm_id")
            if osm_id is not None:
                if osm_id in seen:
                    continue
                seen.add(osm_id)
            rows.append(
                NichePoi(
                    niche_slug=niche_slug,
                    city=city,
                    lat=element["lat"],
                    lon=element["lon"],
                    osm_id=osm_id,
                    name=element.get("name"),
                    tags=element.get("tags"),
                    fetched_at=utcnow(),
                )
            )
        self._session.add_all(rows)
        await commit_or_raise(self._session, "NichePoi")
        return len(rows)

    async def find_pois_near(
        self,
        niche_slug: str,
        city: str,
        lat: float,
        lon: float,
        radius_m: float,
    ) -> list[NichePoi]:
        """Named POIs of a niche inside the radius's bounding box.

        The index-assisted bbox prefilter narrows candidates in SQL;
        the caller decides exact distances (haversine in the service).

        Args:
            niche_slug: Niche slug.
            city: City key the POIs were fetched for.
            lat: Centre latitude.
            lon: Centre longitude.
            radius_m: Search radius in metres.

        Returns:
            Named rows inside the radius bounding box.
        """
        dlat = radius_m * LAT_DEGREES_PER_M
        dlon = radius_m / (111_320 * max(math.cos(math.radians(lat)), 0.01))
        result = await self._session.exec(
            select(NichePoi).where(
                NichePoi.niche_slug == niche_slug,
                NichePoi.city == city,
                NichePoi.name.is_not(None),  # type: ignore[union-attr]
                NichePoi.lat.between(lat - dlat, lat + dlat),
                NichePoi.lon.between(lon - dlon, lon + dlon),
            )
        )
        return list(result.all())

    async def count_pois(
        self, niche_slug: str, city: str, named_only: bool = False
    ) -> int:
        """Count stored POIs of a niche in a city.

        Args:
            niche_slug: Niche slug.
            city: City key.
            named_only: Count only rows carrying a name — separates
                fully-featured downloads from legacy bare coordinates.

        Returns:
            Row count.
        """
        statement = (
            select(func.count())
            .select_from(NichePoi)
            .where(NichePoi.niche_slug == niche_slug, NichePoi.city == city)
        )
        if named_only:
            statement = statement.where(
                NichePoi.name.is_not(None)  # type: ignore[union-attr]
            )
        result = await self._session.exec(statement)
        return result.one()

    async def freshest_fetched_at(
        self, niche_slug: str, city: str
    ) -> datetime | None:
        """Newest fetched_at of the niche+city set — its data age.

        Args:
            niche_slug: Niche slug.
            city: City key.

        Returns:
            Max fetched_at, or None on an empty set.
        """
        result = await self._session.exec(
            select(func.max(NichePoi.fetched_at)).where(
                NichePoi.niche_slug == niche_slug, NichePoi.city == city
            )
        )
        return result.one()

    async def count_adjacent(
        self, from_slug: str, to_slug: str, city: str, radius_m: float
    ) -> int:
        """Count from-POIs having a to-POI inside the radius — in SQL.

        A lat/lon bounding-box prefilter (index-assisted) narrows the
        candidates; the equirectangular distance decides. Exact enough
        at city scale and a few-hundred-metre radius.

        Args:
            from_slug: Source niche slug.
            to_slug: Partner niche slug.
            city: City key.
            radius_m: Adjacency radius in metres.

        Returns:
            Count of source POIs with ≥1 partner POI within the radius.
        """
        result = await self._session.exec(
            text(
                """
                SELECT count(*) FROM niche_pois f
                WHERE f.niche_slug = :from_slug AND f.city = :city
                  AND EXISTS (
                    SELECT 1 FROM niche_pois t
                    WHERE t.niche_slug = :to_slug AND t.city = :city
                      AND t.lat BETWEEN f.lat - :dlat AND f.lat + :dlat
                      AND t.lon BETWEEN f.lon - :r / (111320 * greatest(cos(radians(f.lat)), 0.01))
                                     AND f.lon + :r / (111320 * greatest(cos(radians(f.lat)), 0.01))
                      AND power((t.lon - f.lon)
                                * cos(radians((t.lat + f.lat) / 2)) * 111320, 2)
                        + power((t.lat - f.lat) * 111320, 2) <= :r2
                  )
                """
            ).params(
                from_slug=from_slug,
                to_slug=to_slug,
                city=city,
                dlat=radius_m * LAT_DEGREES_PER_M,
                r=radius_m,
                r2=radius_m * radius_m,
            )
        )
        return result.one()[0]
