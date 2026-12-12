"""Two-session races on write contracts: first-wins, CAS, atomicity.

Per the concurrency contract these tests run real interleavings — two
physical sessions and a barrier — not mocked sequences. A guard that
passes here holds under any production interleaving.
"""

import asyncio

import pytest
from app.domain.proposal_status import ProposalStatus
from app.infrastructure.persistence.exceptions import PersistenceError
from app.infrastructure.persistence.models import (
    NicheColocation,
    Proposal,
)
from app.infrastructure.persistence.repositories import (
    ColocationRepository,
    PoiRepository,
    ProposalRepository,
)
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from tests.helpers.persistence import make_proposal_id

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_respond_race_keeps_exactly_one_answer(test_engine):
    """Two concurrent answers to one proposal: a single winner.

    The conditional UPDATE ... WHERE status=pending serialises the
    race in the database — the loser must see no row to write.
    """
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        proposal_id = await make_proposal_id(session)

    async def respond(status: ProposalStatus) -> Proposal | None:
        async with session_factory() as session:
            return await ProposalRepository(session).respond_first_wins(
                proposal_id, status
            )

    results = await asyncio.gather(
        respond(ProposalStatus.ACCEPTED), respond(ProposalStatus.DECLINED)
    )

    winners = [row for row in results if row is not None]
    assert len(winners) == 1

    async with session_factory() as session:
        proposal = await ProposalRepository(session).get_by_id(proposal_id)
        assert proposal.status in (ProposalStatus.ACCEPTED, ProposalStatus.DECLINED)
        assert proposal.responded_at is not None


async def test_register_view_race_counts_every_view(test_engine):
    """Concurrent views must not lose increments.

    Session A holds a stale copy when B commits its +1; an atomic
    UPDATE is what makes both increments land — a read-modify-write
    in Python would silently drop one.
    """
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        proposal_id = await make_proposal_id(session)

    a_loaded = asyncio.Event()
    b_committed = asyncio.Event()

    async def view_a() -> None:
        async with session_factory() as session:
            repo = ProposalRepository(session)
            proposal = await repo.get_by_id(proposal_id)
            a_loaded.set()
            await b_committed.wait()
            await repo.register_view(proposal)

    async def view_b() -> None:
        await a_loaded.wait()
        async with session_factory() as session:
            repo = ProposalRepository(session)
            proposal = await repo.get_by_id(proposal_id)
            await repo.register_view(proposal)
        b_committed.set()

    await asyncio.gather(view_a(), view_b())

    async with session_factory() as session:
        proposal = await ProposalRepository(session).get_by_id(proposal_id)
        assert proposal.views == 2


async def test_colocation_upsert_race_writes_one_row(test_engine):
    """Concurrent upserts of one natural key → a single row.

    The measurement job can overlap with a manual run; the natural key
    (from_slug, to_slug, city) must be the last line of defence, not
    the select-then-insert sequence in Python.
    """
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)

    async def upsert(total: int) -> NicheColocation | BaseException:
        async with session_factory() as session:
            try:
                return await ColocationRepository(session).upsert(
                    "salon", "coffee", "msk", total, total // 2
                )
            except BaseException as exc:  # noqa: BLE001 — failures count too
                return exc

    results = await asyncio.gather(*(upsert(t) for t in range(6)))
    errors = [r for r in results if isinstance(r, BaseException)]
    assert errors == []

    async with session_factory() as session:
        rows = await session.exec(
            select(func.count())
            .select_from(NicheColocation)
            .where(
                NicheColocation.from_slug == "salon",
                NicheColocation.to_slug == "coffee",
                NicheColocation.city == "msk",
            )
        )
        assert rows.one() == 1


async def test_replace_pois_rolls_back_the_whole_swap(test_engine):
    """A failing insert must not half-swap the stored set.

    The delete and the inserts live in one transaction: a bad element
    at position K rolls both back — the previous download survives.
    """
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        await PoiRepository(session).replace_pois(
            "msk", "salon", [{"lat": 55.7, "lon": 37.6, "osm_id": "OLD"}]
        )

    async with session_factory() as session:
        with pytest.raises(PersistenceError):
            await PoiRepository(session).replace_pois(
                "msk",
                "salon",
                [
                    {"lat": 55.71, "lon": 37.61, "osm_id": "N1"},
                    {"lat": None, "lon": 37.62, "osm_id": "N2"},
                ],
            )

    async with session_factory() as session:
        assert await PoiRepository(session).count_pois("salon", "msk") == 1


async def test_colocation_upsert_replay_updates_not_duplicates(test_engine):
    """Re-measuring the same pair updates the row — idempotent replay."""
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = ColocationRepository(session)
        await repo.upsert("salon", "coffee", "msk", 100, 25)
        await repo.upsert("salon", "coffee", "msk", 200, 50)

        rows = await session.exec(
            select(NicheColocation).where(
                NicheColocation.from_slug == "salon",
                NicheColocation.city == "msk",
            )
        )
        stored = list(rows.all())

    assert len(stored) == 1
    assert stored[0].total == 200
    assert stored[0].pct == 25
