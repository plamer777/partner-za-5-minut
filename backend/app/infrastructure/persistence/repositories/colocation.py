"""Repository over measured niche co-location."""

from datetime import datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.infrastructure.persistence.exceptions import commit_or_raise
from app.infrastructure.persistence.models import NicheColocation, utcnow


class ColocationRepository:
    """Stores and reads measured co-location of niche pairs."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Open async session of the request/operation.
        """
        self._session = session

    async def list_by_from(self, from_slug: str) -> list[NicheColocation]:
        """List all measured rows for a source niche.

        Args:
            from_slug: Source niche slug.

        Returns:
            Measurements across all cities.
        """
        result = await self._session.exec(
            select(NicheColocation).where(NicheColocation.from_slug == from_slug)
        )
        return list(result.all())

    async def upsert(
        self, from_slug: str, to_slug: str, city: str, total: int, near: int
    ) -> NicheColocation:
        """Insert or refresh a measurement for pair + city — atomically.

        INSERT ... ON CONFLICT on the (from,to,city) unique key makes
        concurrent refreshes land on one row; a select-then-insert
        sequence would duplicate under a race.

        Args:
            from_slug: Source niche slug.
            to_slug: Partner niche slug.
            city: City the measurement was taken in.
            total: From-niche POIs in the city bbox.
            near: Of them, POIs with a partner POI inside the radius.

        Returns:
            The stored row.
        """
        pct = min(100, round(100 * near / total)) if total else 0
        measured_at = utcnow()
        statement = (
            pg_insert(NicheColocation)
            .values(
                from_slug=from_slug,
                to_slug=to_slug,
                city=city,
                total=total,
                near=near,
                pct=pct,
                measured_at=measured_at,
            )
            .on_conflict_do_update(
                constraint="uq_niche_colocations_pair_city",
                set_={
                    "total": total,
                    "near": near,
                    "pct": pct,
                    "measured_at": measured_at,
                },
            )
        )
        await self._session.exec(statement)
        await commit_or_raise(self._session, "NicheColocation")

        result = await self._session.exec(
            select(NicheColocation).where(
                NicheColocation.from_slug == from_slug,
                NicheColocation.to_slug == to_slug,
                NicheColocation.city == city,
            )
        )
        return result.one()

    async def stats_map(self, from_slug: str) -> dict[str, tuple[int, int]]:
        """Aggregate measured adjacency per partner across cities.

        Args:
            from_slug: Source niche slug.

        Returns:
            to_slug → (weighted pct, summed sample size) over all cities.
        """
        rows = await self.list_by_from(from_slug)
        by_pair: dict[str, list[tuple[int, int]]] = {}
        for row in rows:
            by_pair.setdefault(row.to_slug, []).append((row.near, row.total))

        stats = {}
        for to_slug, samples in by_pair.items():
            near = sum(n for n, _ in samples)
            total = sum(t for _, t in samples)
            if total:
                stats[to_slug] = (min(100, round(100 * near / total)), total)
        return stats

    async def freshest(self) -> datetime | None:
        """Return the newest measurement timestamp.

        Returns:
            Max measured_at across rows, or None on an empty table.
        """
        result = await self._session.exec(
            select(NicheColocation.measured_at).order_by(
                NicheColocation.measured_at.desc()  # type: ignore[attr-defined]
            ).limit(1)
        )
        return result.first()
