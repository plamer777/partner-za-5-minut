"""StatsSeeder: stats.json → niche_colocations on an empty table only."""

import pytest
from app.infrastructure.persistence.models import NicheColocation
from app.infrastructure.persistence.stats_seeding import StatsSeeder
from sqlmodel import select

from tests.helpers.tracking import session_factory

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_seed_fills_colocations_from_stats_json(test_engine):
    """An empty table gets the exported measurements."""
    factory = session_factory(test_engine)
    async with factory() as session:
        await StatsSeeder(session).seed_if_empty()

        result = await session.exec(select(NicheColocation))
        rows = result.all()

        assert len(rows) > 0
        row = next(r for r in rows if r.city == "moscow")
        assert row.total > 0
        assert 0 <= row.pct <= 100
        assert row.near <= row.total


async def test_seed_is_idempotent(test_engine):
    """A second run on a populated table inserts nothing."""
    factory = session_factory(test_engine)
    async with factory() as session:
        await StatsSeeder(session).seed_if_empty()
        before = (await session.exec(select(NicheColocation))).all()

        await StatsSeeder(session).seed_if_empty()
        after = (await session.exec(select(NicheColocation))).all()

        assert len(after) == len(before)
