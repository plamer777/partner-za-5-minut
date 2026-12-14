"""Load measured niche co-locations from stats.json into an empty database.

The measurements are precomputed aggregates (pair x city ≈ 84 rows) —
deploys get real percentages without downloading city POIs first. The
scheduled refresh task re-measures them when they go stale, so seeded
timestamps stay honest rather than stamped fresh.
"""

import json
from datetime import datetime
from pathlib import Path

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.infrastructure.persistence.models import NicheColocation

STATS_PATH = Path(__file__).resolve().parent / "stats.json"


class StatsSeeder:
    """Fills niche_colocations from stats.json on first start."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the seeder to a session.

        Args:
            session: Open async session.
        """
        self._session = session

    async def seed_if_empty(self) -> None:
        """Insert stat rows when niche_colocations is empty."""
        result = await self._session.exec(select(NicheColocation))
        if result.first() is not None:
            return

        stats = json.loads(STATS_PATH.read_text(encoding="utf-8"))
        for row in stats:
            self._session.add(
                NicheColocation(
                    from_slug=row["from_slug"],
                    to_slug=row["to_slug"],
                    city=row["city"],
                    total=row["total"],
                    near=row["near"],
                    pct=row["pct"],
                    measured_at=datetime.fromisoformat(row["measured_at"]),
                )
            )
        await self._session.commit()
