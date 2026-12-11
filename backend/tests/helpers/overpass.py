"""Scripted Overpass transports for co-location tests.

Doubles live on the system boundary: a MockTransport handler answers the
exact Overpass queries the service emits, so tests cover the request
shape and retry logic without the network.
"""

import httpx
from app.core.settings import Settings
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
    PoiRepository,
)
from app.services.colocation_service import ColocationService
from sqlmodel.ext.asyncio.session import AsyncSession

from .data import TEST_COLOCATION_CITIES

# Scripted POI sets: 4 salons, 1 coffee placed near the first salon
# (~140 m north-east) — a quarter of salons has a cafe within 300 m.
SALON_POIS = [(55.70, 37.60), (55.75, 37.65), (55.80, 37.55), (55.60, 37.70)]
COFFEE_POIS = [(55.701, 37.601)]


def fast_colocation_settings(config: Settings) -> Settings:
    """Shrink a collection run to one city with zero pauses.

    Args:
        config: Migrated test settings.

    Returns:
        Settings copy tuned for a fast single-city pass.
    """
    return config.model_copy(
        update={
            "COLOCATION_CITIES": TEST_COLOCATION_CITIES,
            "COLOCATION_REQUEST_PAUSE_S": 0,
            "COLOCATION_RETRY_PAUSE_S": 0,
        }
    )


def scripted_client(handler) -> httpx.AsyncClient:
    """Build an async client over a scripted transport.

    Args:
        handler: MockTransport handler deciding every reply.

    Returns:
        Client that never touches the network.
    """
    return httpx.AsyncClient(
        transport=httpx.MockTransport(handler), timeout=30.0
    )


def colocation_service(
    config: Settings, session: AsyncSession, client: httpx.AsyncClient
) -> ColocationService:
    """Assemble the collection service on a test session and transport.

    Args:
        config: Test settings.
        session: Open async session.
        client: Script-transported AsyncClient.

    Returns:
        Wired ColocationService.
    """
    return ColocationService(
        config=config,
        catalog_repo=CatalogRepository(session),
        colocation_repo=ColocationRepository(session),
        poi_repo=PoiRepository(session),
        http_client=client,
    )


def poi_reply(request: httpx.Request) -> httpx.Response:
    """Answer `out center` queries with scripted coordinates.

    Args:
        request: Captured request holding the Overpass query.

    Returns:
        Elements carrying lat/lon, keyed by the query's tag signature.
    """
    body = request.content.decode()
    if '"shop"="hairdresser"' in body and '"shop"="beauty"' in body:
        points = SALON_POIS
    elif '"amenity"="cafe"' in body and '"restaurant"' not in body:
        points = COFFEE_POIS
    else:
        points = []

    elements = [{"type": "node", "lat": lat, "lon": lon} for lat, lon in points]
    return httpx.Response(200, json={"elements": elements})


def unavailable_reply(_request: httpx.Request) -> httpx.Response:
    """Reply 503 as a rate-limited mirror would.

    Args:
        _request: Captured request, ignored by this failure double.

    Returns:
        A gateway-style failure for every query.
    """
    return httpx.Response(503, text="rate limited")
