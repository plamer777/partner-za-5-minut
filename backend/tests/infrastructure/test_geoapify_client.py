"""Geoapify client: scripted transport covers request shape + mapping."""

import httpx
import pytest
from app.core.settings import NICHE_GEOAPIFY_CATEGORIES, NICHE_OSM_TAGS, settings
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.chain_client import GeoClientChain
from app.infrastructure.geo.geoapify_client import GeoapifyClient

from tests.helpers.doubles import FakeGeoClient


def _client(handler) -> GeoapifyClient:
    """Build a GeoapifyClient over a scripted transport.

    Args:
        handler: MockTransport handler deciding every reply.

    Returns:
        Client that never touches the network.
    """
    config = settings.model_copy(update={"GEOAPIFY_API_KEY": "test-key"})
    return GeoapifyClient(
        config,
        http_client=httpx.AsyncClient(
            transport=httpx.MockTransport(handler), timeout=5.0
        ),
    )


def _places_reply(request: httpx.Request) -> httpx.Response:
    """Answer /v2/places with two GeoJSON features.

    Args:
        request: Captured request — assertions cover the query shape.

    Returns:
        FeatureCollection carrying OSM tags in datasource.raw.
    """
    assert "/v2/places" in str(request.url)
    assert request.url.params["categories"] == "catering.cafe"
    assert request.url.params["filter"].startswith("circle:37.6173,55.7558,700")
    assert request.url.params["apiKey"] == "test-key"
    features = [
        {
            "properties": {
                "name": "Кофе и точка",
                "lat": 55.756,
                "lon": 37.617,
                "datasource": {
                    "raw": {
                        "osm_type": "node",
                        "osm_id": 123,
                        "name": "Кофе и точка",
                        "amenity": "cafe",
                        "addr:street": "Тверская",
                        "addr:housenumber": "3",
                        "contact:phone": "+7 495 000-00-02",
                    }
                },
            }
        }
    ]
    return httpx.Response(200, json={"type": "FeatureCollection", "features": features})


async def test_find_places_maps_categories_and_elements() -> None:
    """OSM tags translate to Geoapify categories; features to elements."""
    client = _client(_places_reply)
    elements = await client.find_places(
        55.7558, 37.6173, [("amenity", "cafe")], 700
    )

    assert len(elements) == 1
    assert elements[0]["type"] == "node"
    assert elements[0]["id"] == "123"
    assert elements[0]["tags"]["amenity"] == "cafe"
    assert elements[0]["tags"]["contact:phone"] == "+7 495 000-00-02"


async def test_find_places_unknown_tag_raises_before_request() -> None:
    """A tag with no category mapping raises without touching the API."""
    client = _client(lambda _r: httpx.Response(500))
    with pytest.raises(ExternalServiceError):
        await client.find_places(55.0, 37.0, [("no_such", "tag")], 100)


async def test_geocode_returns_first_hit() -> None:
    """Geocode resolves text into lat/lon/display."""
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "properties": {
                            "lat": 55.75,
                            "lon": 37.61,
                            "formatted": "Москва, Тверская, 1",
                        }
                    }
                ]
            },
        )

    client = _client(handler)
    geo = await client.geocode("Тверская 1")
    assert geo == {"lat": 55.75, "lon": 37.61, "display": "Москва, Тверская, 1"}


async def test_lookup_addresses_hands_off_to_next_provider() -> None:
    """OSM-id lookup is unsupported — the chain falls through to OSM."""
    client = _client(lambda _r: httpx.Response(200))
    with pytest.raises(ExternalServiceError):
        await client.lookup_addresses(["N1"])


async def test_chain_falls_through_on_provider_failure() -> None:
    """First provider erroring → the chain answers from the second."""
    failing = _client(lambda _r: httpx.Response(503))
    fallback = FakeGeoClient()
    fallback.places_result = [{"type": "node", "id": 1}]

    chain = GeoClientChain([failing, fallback])
    elements = await chain.find_places(55.0, 37.0, [("amenity", "cafe")], 100)
    assert elements == [{"type": "node", "id": 1}]


def test_every_niche_has_a_category_mapping() -> None:
    """Guard: each catalog niche maps to at least one Geoapify category."""
    assert set(NICHE_OSM_TAGS) == set(NICHE_GEOAPIFY_CATEGORIES)
