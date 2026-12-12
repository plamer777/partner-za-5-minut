"""Scripted Overpass transports for co-location tests.

Doubles live on the system boundary: a MockTransport handler answers the
exact Overpass queries the service emits, so tests cover the request
shape and retry logic without the network.
"""

import urllib.parse

import httpx
from app.core.settings import Settings
from app.infrastructure.geo.osm_client import OsmClient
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


def osm_client(handler, urls: str = "http://m1/api,http://m2/api") -> OsmClient:
    """Assemble an OsmClient over a scripted transport.

    Args:
        handler: MockTransport handler keyed by request host.
        urls: Comma-separated mirror list.

    Returns:
        OsmClient that never touches the network.
    """
    config = Settings(OSM_OVERPASS_URLS=urls, GEO_TIMEOUT_SECONDS=5.0)
    return OsmClient(
        config,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


def colocation_service(
    config: Settings, session: AsyncSession, client: httpx.AsyncClient
) -> ColocationService:
    """Assemble the collection service on a test session and transport.

    Args:
        config: Test settings.
        session: Open async session.
        client: Script-transported AsyncClient (wrapped in OsmClient).

    Returns:
        Wired ColocationService.
    """
    return ColocationService(
        config=config,
        catalog_repo=CatalogRepository(session),
        colocation_repo=ColocationRepository(session),
        poi_repo=PoiRepository(session),
        geo_client=OsmClient(config, http_client=client),
    )


def poi_reply(request: httpx.Request) -> httpx.Response:
    """Answer `out center tags` queries with scripted coordinates.

    Elements carry a name and category tag — the stored set must stay
    usable for the local nearby search, not only for measurements.

    Args:
        request: Captured request holding the Overpass query.

    Returns:
        Elements carrying lat/lon/tags, keyed by the query's signature.
    """
    body = urllib.parse.unquote_plus(request.content.decode())
    if '"shop"="hairdresser"' in body and '"shop"="beauty"' in body:
        points, tag = SALON_POIS, "hairdresser"
    elif '"amenity"="cafe"' in body and '"restaurant"' not in body:
        points, tag = COFFEE_POIS, "cafe"
    else:
        points, tag = [], None

    elements = [
        {
            "type": "node",
            "id": idx,
            "lat": lat,
            "lon": lon,
            "tags": {"name": f"Poi {idx}", ("shop" if tag == "hairdresser" else "amenity"): tag},
        }
        for idx, (lat, lon) in enumerate(points)
    ]
    return httpx.Response(200, json={"elements": elements})


def empty_reply(_request: httpx.Request) -> httpx.Response:
    """Reply with a successful but empty element set.

    Args:
        _request: Captured request, ignored by this double.

    Returns:
        An empty Overpass payload for every query.
    """
    return httpx.Response(200, json={"elements": []})


def unavailable_reply(_request: httpx.Request) -> httpx.Response:
    """Reply 503 as a rate-limited mirror would.

    Args:
        _request: Captured request, ignored by this failure double.

    Returns:
        A gateway-style failure for every query.
    """
    return httpx.Response(503, text="rate limited")
