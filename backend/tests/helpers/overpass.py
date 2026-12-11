"""Scripted Overpass transports for co-location tests.

Doubles live on the system boundary: a MockTransport handler answers the
exact Overpass queries the service emits, so tests cover the request
shape and retry logic without the network.
"""

import httpx
from app.core.settings import Settings

from .data import TEST_COLOCATION_CITIES

# Scripted reply values: every from-POI count is 100, every near-count 25.
ALL_POIS_TOTAL = 100
NEAR_POIS_TOTAL = 25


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


def count_reply(request: httpx.Request) -> httpx.Response:
    """Reply 100 for all-POI counts and 25 for near-counts.

    Args:
        request: Captured request holding the Overpass query.

    Returns:
        Synthetic Overpass count response.
    """
    body = request.content.decode()
    total = NEAR_POIS_TOTAL if ".src" in body else ALL_POIS_TOTAL
    return httpx.Response(200, json={"elements": [{"tags": {"total": str(total)}}]})


def unavailable_reply(_request: httpx.Request) -> httpx.Response:
    """Reply 503 as a rate-limited mirror would.

    Args:
        _request: Captured request, ignored by this failure double.

    Returns:
        A gateway-style failure for every query.
    """
    return httpx.Response(503, text="rate limited")
