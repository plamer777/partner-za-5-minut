"""Geoapify client: scripted transport covers request shape + mapping."""

import httpx
import pytest
from app.core.settings import NICHE_GEOAPIFY_CATEGORIES, NICHE_OSM_TAGS
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.chain_client import GeoClientChain

from tests.helpers.doubles import FakeGeoClient
from tests.helpers.geoapify import (
    geoapify_client,
    geoapify_feature,
    places_reply,
)


async def test_find_places_maps_categories_and_elements() -> None:
    """OSM tags translate to Geoapify categories; features to elements."""
    client = geoapify_client(places_reply)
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
    client = geoapify_client(lambda _r: httpx.Response(500))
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

    client = geoapify_client(handler)
    geo = await client.geocode("Тверская 1")
    assert geo == {"lat": 55.75, "lon": 37.61, "display": "Москва, Тверская, 1"}


async def test_geocode_hit_without_geometry_is_provider_error() -> None:
    """A malformed feature must surface as 502-class, not KeyError/500."""
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"features": [{"properties": {"formatted": "?"}}]}
        )

    client = geoapify_client(handler)
    with pytest.raises(ExternalServiceError):
        await client.geocode("Тверская 1")


async def test_lookup_addresses_hands_off_to_next_provider() -> None:
    """OSM-id lookup is unsupported — the chain falls through to OSM."""
    client = geoapify_client(lambda _r: httpx.Response(200))
    with pytest.raises(ExternalServiceError):
        await client.lookup_addresses(["N1"])


async def test_chain_falls_through_on_provider_failure() -> None:
    """First provider erroring → the chain answers from the second."""
    failing = geoapify_client(lambda _r: httpx.Response(503))
    fallback = FakeGeoClient()
    fallback.places_result = [{"type": "node", "id": 1}]

    chain = GeoClientChain([failing, fallback])
    elements = await chain.find_places(55.0, 37.0, [("amenity", "cafe")], 100)
    assert elements == [{"type": "node", "id": 1}]


async def test_chain_falls_through_on_empty_result() -> None:
    """An empty answer is not coverage — the next provider gets asked.

    Geoapify legitimately returns zero where its taxonomy misses the
    niche (e.g. craft=builder); OSM coverage must still be consulted.
    """
    empty = geoapify_client(
        lambda _r: httpx.Response(200, json={"features": []})
    )
    fallback = FakeGeoClient()
    fallback.places_result = [{"type": "node", "id": 9}]

    chain = GeoClientChain([empty, fallback])
    elements = await chain.find_places(55.0, 37.0, [("amenity", "cafe")], 100)
    assert elements == [{"type": "node", "id": 9}]
    assert len(fallback.places_calls) == 1


async def test_chain_empty_everywhere_returns_last_empty() -> None:
    """Every provider honestly empty → empty result, not an error."""
    empty = geoapify_client(
        lambda _r: httpx.Response(200, json={"features": []})
    )
    fallback = FakeGeoClient()  # places_result defaults to []

    chain = GeoClientChain([empty, fallback])
    assert await chain.find_places(55.0, 37.0, [("amenity", "cafe")], 100) == []


async def test_fetch_pois_subdivides_on_page_boundary() -> None:
    """A full 500-feature page signals truncation — cells go deeper.

    The outer rect answers exactly one full page; every quadrant cell
    then pages dry with its own features — the union is deduplicated.
    """
    full_rect = "rect:37.3,55.55,37.95,55.95"
    cells_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        rect = request.url.params["filter"]
        if int(request.url.params["offset"]) > 0:
            features = []  # later pages run dry, as the real API does
        elif rect == full_rect:
            features = [geoapify_feature(i) for i in range(500)]
        else:
            cells_seen.append(rect)
            idx = len(cells_seen)
            features = [geoapify_feature(500 + idx * 10), geoapify_feature(501 + idx * 10)]
        return httpx.Response(
            200, json={"type": "FeatureCollection", "features": features}
        )

    client = geoapify_client(handler)
    elements = await client.fetch_pois(
        (55.55, 37.3, 55.95, 37.95), [("amenity", "cafe")]
    )

    assert len(elements) == 508
    assert len(cells_seen) == 4  # all four quadrants of moscow bbox


async def test_fetch_pois_dedupes_repeated_osm_ids() -> None:
    """Pages re-serving the same place collapse to one element."""
    def handler(_request: httpx.Request) -> httpx.Response:
        features = [geoapify_feature(7), geoapify_feature(7), geoapify_feature(8)]
        return httpx.Response(
            200, json={"type": "FeatureCollection", "features": features}
        )

    client = geoapify_client(handler)
    elements = await client.fetch_pois(
        (55.55, 37.3, 55.95, 37.95), [("amenity", "cafe")]
    )
    assert [e["osm_id"] for e in elements] == ["N7", "N8"]


async def test_fetch_pois_normalises_numeric_names() -> None:
    """raw.name occasionally arrives numeric — store it as text."""
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"type": "FeatureCollection", "features": [geoapify_feature(1, 24)]},
        )

    client = geoapify_client(handler)
    elements = await client.fetch_pois(
        (55.55, 37.3, 55.95, 37.95), [("amenity", "cafe")]
    )
    assert elements[0]["name"] == "24"
    assert elements[0]["tags"]["name"] == "24"


def test_mapped_niches_are_a_subset_of_tagged_niches() -> None:
    """Guard: only honestly-mappable niches get Geoapify categories.

    repair/photo/yoga stay unmapped — their tag sets (craft=builder,
    craft=photographer, sport=yoga) lose coverage in translation, so
    the chain must reach Overpass for them instead.
    """
    assert set(NICHE_GEOAPIFY_CATEGORIES) <= set(NICHE_OSM_TAGS)
    assert {"repair", "photo", "yoga"} - set(NICHE_GEOAPIFY_CATEGORIES) == {
        "repair",
        "photo",
        "yoga",
    }
