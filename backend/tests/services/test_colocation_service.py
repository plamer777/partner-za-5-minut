"""Co-location collection: scripted Overpass, staleness, persistence."""

import pytest
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
)
from app.services.colocation_service import ColocationService
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from tests.helpers.overpass import (
    NEAR_POIS_TOTAL,
    count_reply,
    fast_colocation_settings,
    scripted_client,
    unavailable_reply,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_refresh_stores_measured_pairs(test_engine, migrated_test_settings):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        service = ColocationService(
            config=fast_colocation_settings(migrated_test_settings),
            catalog_repo=CatalogRepository(session),
            colocation_repo=ColocationRepository(session),
            http_client=scripted_client(count_reply),
        )
        written = await service.refresh()

        rows = await ColocationRepository(session).list_by_from("salon")
    assert written > 0
    assert all(row.pct == NEAR_POIS_TOTAL for row in rows)


async def test_refresh_failure_writes_nothing(test_engine, migrated_test_settings):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = ColocationRepository(session)
        service = ColocationService(
            config=fast_colocation_settings(migrated_test_settings),
            catalog_repo=CatalogRepository(session),
            colocation_repo=repo,
            http_client=scripted_client(unavailable_reply),
        )
        with pytest.raises(ExternalServiceError):
            await service.refresh()

        assert await repo.list_by_from("salon") == []


async def test_is_stale_states(test_engine, migrated_test_settings):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = ColocationRepository(session)
        service = ColocationService(
            config=fast_colocation_settings(migrated_test_settings),
            catalog_repo=CatalogRepository(session),
            colocation_repo=repo,
            http_client=scripted_client(count_reply),
        )

        assert await service.is_stale() is True
        await repo.upsert("salon", "coffee", "msk", 100, 25)
        assert await service.is_stale() is False


async def test_score_map_averages_cities(test_engine):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = ColocationRepository(session)
        await repo.upsert("salon", "coffee", "msk", 100, 25)
        await repo.upsert("salon", "coffee", "ekb", 100, 75)

        assert await repo.score_map("salon") == {"coffee": 50}
