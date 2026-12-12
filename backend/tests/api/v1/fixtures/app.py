"""Application fixtures for API endpoint tests."""

from collections.abc import AsyncIterator

import httpx
import pytest_asyncio
from app.app_factory import create_app
from app.core.container import Container
from app.core.settings import Settings
from tests.helpers.doubles import FakeGeoClient, FakeStorage, MemoryGeoCache


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def test_container(
    migrated_test_settings: Settings,
) -> AsyncIterator[Container]:
    """Provide a session-scoped container over the test database.

    The container's `init()` seeds the catalog once; mutable tables are
    truncated per-test by `clean_mutable_tables`.

    Args:
        migrated_test_settings: Settings of the disposable database.

    Yields:
        `Container` with doubles on the geo and storage boundaries.
    """
    container = Container(
        migrated_test_settings,
        FakeGeoClient(),
        FakeStorage(),
        cache=MemoryGeoCache(),
    )
    await container.init()
    yield container
    await container.aclose()


@pytest_asyncio.fixture
def fake_storage(test_container: Container) -> FakeStorage:
    """Return the in-memory storage inside the test container.

    Args:
        test_container: Session container with the double on the boundary.

    Returns:
        The `FakeStorage`; the object map resets per test.
    """
    storage = test_container.storage
    assert isinstance(storage, FakeStorage)
    storage.objects.clear()
    storage.put_calls.clear()
    return storage


@pytest_asyncio.fixture
def fake_geo(test_container: Container) -> FakeGeoClient:
    """Return the scripted geo client inside the test container.

    Args:
        test_container: Session container with the double on the boundary.

    Returns:
        The `FakeGeoClient`; tests set its script and read its call log.
    """
    geo = test_container.geo_client
    assert isinstance(geo, FakeGeoClient)
    # Shared for the session — cache and call log reset per test.
    cache = test_container.cache
    assert isinstance(cache, MemoryGeoCache)
    cache.entries.clear()
    geo.geocode_calls.clear()
    geo.suggest_calls.clear()
    geo.places_calls.clear()
    geo.lookup_calls.clear()
    geo.geocode_result = None
    geo.geocode_error = None
    geo.suggest_result = []
    geo.suggest_error = None
    geo.places_result = []
    geo.places_error = None
    geo.lookup_result = {}
    geo.lookup_error = None
    return geo


@pytest_asyncio.fixture
async def http_client(
    test_container: Container,
    migrated_test_settings: Settings,
) -> AsyncIterator[httpx.AsyncClient]:
    """Provide an HTTP client over the app wired to the test container.

    ASGITransport does not run the lifespan, so the session container is
    attached to `app.state` directly — the same path `get_container` reads.

    Args:
        test_container: Session container with the fake geo client.
        migrated_test_settings: Settings of the disposable database.

    Yields:
        `httpx.AsyncClient` bound to the ASGI app.
    """
    app = create_app(migrated_test_settings)
    app.state.container = test_container
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        yield client
