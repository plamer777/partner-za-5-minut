"""Co-location collection: scripted Overpass, staleness, persistence."""

import pytest
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
    PoiRepository,
)
from app.services.colocation_service import ColocationService
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from tests.helpers.doubles import FakeGeoClient
from tests.helpers.overpass import (
    colocation_service,
    empty_reply,
    fast_colocation_settings,
    poi_reply,
    scripted_client,
    unavailable_reply,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_refresh_stores_measured_pairs(test_engine, migrated_test_settings):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        service = colocation_service(
            fast_colocation_settings(migrated_test_settings),
            session,
            scripted_client(poi_reply),
        )
        written = await service.refresh()

        # Scripted POIs: 1 of 4 salons has a cafe within 300 m → 25%;
        # the only cafe has a salon nearby → 100%.
        salon_rows = await ColocationRepository(session).list_by_from("salon")
        coffee_rows = await ColocationRepository(session).list_by_from("coffee")
        poi_repo = PoiRepository(session)
        poi_count = await poi_repo.count_pois("salon", "msk")
        # Downloaded rows must stay usable for the local nearby search:
        # names and tags persist alongside the coordinates.
        named = await poi_repo.find_pois_near(
            "coffee", "msk", 55.701, 37.601, 500
        )

    assert written > 0
    assert [(r.to_slug, r.pct) for r in salon_rows] == [("coffee", 25)]
    assert [(r.to_slug, r.pct) for r in coffee_rows] == [("salon", 100)]
    assert poi_count == 4
    assert [row.name for row in named] == ["Poi 0"]
    assert named[0].tags["amenity"] == "cafe"
    assert named[0].osm_id == "N0"


async def test_refresh_failure_writes_nothing(test_engine, migrated_test_settings):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = ColocationRepository(session)
        poi_repo = PoiRepository(session)
        service = colocation_service(
            fast_colocation_settings(migrated_test_settings),
            session,
            scripted_client(unavailable_reply),
        )
        with pytest.raises(ExternalServiceError):
            await service.refresh()

        assert await repo.list_by_from("salon") == []
        assert await poi_repo.count_pois("salon", "msk") == 0


async def test_is_stale_states(test_engine, migrated_test_settings):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = ColocationRepository(session)
        service = colocation_service(
            fast_colocation_settings(migrated_test_settings),
            session,
            scripted_client(poi_reply),
        )

        assert await service.is_stale() is True
        await repo.upsert("salon", "coffee", "msk", 100, 25)
        assert await service.is_stale() is False


async def test_stats_map_averages_cities(test_engine):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = ColocationRepository(session)
        await repo.upsert("salon", "coffee", "msk", 100, 25)
        await repo.upsert("salon", "coffee", "ekb", 100, 75)

        assert await repo.stats_map("salon") == {"coffee": (50, 200)}


async def test_count_adjacent_respects_radius(test_engine):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = PoiRepository(session)
        await repo.replace_pois(
            "msk", "salon",
            [{"lat": 55.70, "lon": 37.60}, {"lat": 55.80, "lon": 37.55}],
        )
        # ~128 m from the first salon, ~5.5 km from the second.
        await repo.replace_pois(
            "msk", "coffee", [{"lat": 55.701, "lon": 37.601}]
        )

        assert await repo.count_adjacent("salon", "coffee", "msk", 300) == 1
        assert await repo.count_adjacent("salon", "coffee", "msk", 100) == 0


async def test_empty_download_keeps_previous_pois(
    test_engine, migrated_test_settings
):
    """A provider-wide empty result must not wipe the stored set.

    A transient outage returning honest empties would otherwise erase
    every niche's table — the refresh keeps the previous rows instead.
    """
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        poi_repo = PoiRepository(session)
        await poi_repo.replace_pois(
            "msk",
            "salon",
            [{"lat": 55.70, "lon": 37.60, "osm_id": "N1", "name": "Old"}],
        )
        service = colocation_service(
            fast_colocation_settings(migrated_test_settings),
            session,
            scripted_client(empty_reply),
        )

        assert await service.refresh() == 0
        assert await poi_repo.count_pois("salon", "msk") == 1


async def test_download_drops_elements_outside_niche_tags(
    test_engine, migrated_test_settings
):
    """Provider categories overshoot niche tag sets — filter on ingest.

    Geoapify's service.beauty includes tattoo parlours: storing them
    under the barbershop slug would inflate adjacency denominators and
    the local-search gate while never being displayed.
    """
    fake_geo = FakeGeoClient()
    fake_geo.fetch_pois_result = [
        {
            "lat": 55.70,
            "lon": 37.60,
            "osm_id": "N1",
            "name": "Стрижка",
            "tags": {"shop": "hairdresser", "name": "Стрижка"},
        },
        {
            "lat": 55.71,
            "lon": 37.61,
            "osm_id": "N2",
            "name": "Тату",
            "tags": {"shop": "tattoo", "name": "Тату"},
        },
    ]
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        service = ColocationService(
            config=fast_colocation_settings(migrated_test_settings),
            catalog_repo=CatalogRepository(session),
            colocation_repo=ColocationRepository(session),
            poi_repo=PoiRepository(session),
            geo_client=fake_geo,
        )
        await service.refresh()

        rows = await PoiRepository(session).find_pois_near(
            "salon", "msk", 55.70, 37.60, 5_000
        )

    assert [row.osm_id for row in rows] == ["N1"]


async def test_replace_pois_dedupes_repeated_osm_ids(test_engine):
    """The same object twice in a download must not double-count."""
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        repo = PoiRepository(session)
        element = {
            "lat": 55.70,
            "lon": 37.60,
            "osm_id": "N42",
            "name": "Дубль",
        }
        stored = await repo.replace_pois(
            "msk", "salon", [element, dict(element), {**element, "osm_id": "N43"}]
        )

        assert stored == 2
        assert await repo.count_pois("salon", "msk") == 2
