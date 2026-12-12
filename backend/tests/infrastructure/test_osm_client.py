"""OsmClient Overpass racing: error bodies and dead mirrors must not win."""

import httpx
import pytest
from app.core.settings import Settings
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.osm_client import OsmClient


def _client(handler, urls: str = "http://m1/api,http://m2/api") -> OsmClient:
    """Assemble the client over a scripted transport.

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


async def test_error_body_mirror_loses_to_a_real_answer() -> None:
    """A 200 {"error": ...} payload is a failure, not an empty result."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "m1":
            return httpx.Response(200, json={"error": "permanently banned"})
        return httpx.Response(200, json={"elements": [{"type": "node", "id": 1}]})

    elements = await _client(handler).find_places(
        55.75, 37.61, [("amenity", "cafe")], 700
    )
    assert elements == [{"type": "node", "id": 1}]


async def test_all_mirrors_failing_raises_external_error() -> None:
    """When every mirror dies the caller gets a 502, not silent emptiness."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="rate limited")

    with pytest.raises(ExternalServiceError):
        await _client(handler).find_places(
            55.75, 37.61, [("amenity", "cafe")], 700
        )


async def test_dead_mirror_does_not_block_the_fast_one() -> None:
    """A connect error on one mirror still yields the other's elements."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "m1":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={"elements": [{"type": "node", "id": 7}]})

    elements = await _client(handler).find_places(
        55.75, 37.61, [("amenity", "cafe")], 700
    )
    assert elements == [{"type": "node", "id": 7}]
