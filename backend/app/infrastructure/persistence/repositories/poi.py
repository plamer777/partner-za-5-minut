"""Repository over the downloaded OSM POI coordinates."""

from sqlalchemy import delete, func, text
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.settings import LAT_DEGREES_PER_M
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
        self, city: str, niche_slug: str, points: list[tuple[float, float]]
    ) -> int:
        """Swap the stored POI set of a niche+city for a fresh download.

        Args:
            city: City the points were fetched for.
            niche_slug: Niche the points belong to.
            points: (lat, lon) coordinates.

        Returns:
            Count of stored points.
        """
        await self._session.exec(
            delete(NichePoi).where(
                NichePoi.niche_slug == niche_slug, NichePoi.city == city
            )
        )
        self._session.add_all(
            NichePoi(
                niche_slug=niche_slug, city=city, lat=lat, lon=lon,
                fetched_at=utcnow(),
            )
            for lat, lon in points
        )
        await self._session.commit()
        return len(points)

    async def count_pois(self, niche_slug: str, city: str) -> int:
        """Count stored POIs of a niche in a city.

        Args:
            niche_slug: Niche slug.
            city: City key.

        Returns:
            Row count.
        """
        result = await self._session.exec(
            select(func.count())
            .select_from(NichePoi)
            .where(NichePoi.niche_slug == niche_slug, NichePoi.city == city)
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
