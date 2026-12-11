"""Tests for the /nearby endpoint: geo boundary is a scripted fake."""

import httpx
from app.domain.exceptions import ExternalServiceError

from tests.helpers.builders import geocode_result, osm_place
from tests.helpers.data import CENTER_LAT, CENTER_LON
from tests.helpers.doubles import FakeGeoClient


async def test_unknown_niche_returns_404_and_never_calls_geo(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Guard before effect: an unknown niche never touches the external API."""
    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва, Тверская 1", "niche_slug": "xxx"}
    )

    assert response.status_code == 404
    assert len(fake_geo.geocode_calls) == 0
    assert len(fake_geo.places_calls) == 0


async def test_unresolvable_address_returns_404(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Geocoder miss maps to 404; the places search is never called."""
    fake_geo.geocode_result = None

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "нет такого места", "niche_slug": "coffee"}
    )

    assert response.status_code == 404
    assert len(fake_geo.places_calls) == 0


async def test_geocoder_failure_maps_to_502(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """External geocoder outage maps to 502, not 500."""
    fake_geo.geocode_error = ExternalServiceError("Nominatim", "down")

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )
    assert response.status_code == 502


async def test_overpass_failure_maps_to_502(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Nearby-search outage maps to 502."""
    fake_geo.geocode_result = geocode_result(CENTER_LAT, CENTER_LON, "Москва")
    fake_geo.places_error = ExternalServiceError("Overpass", "all mirrors down")

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )
    assert response.status_code == 502


async def test_places_sorted_by_distance_and_unnamed_filtered(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Places are sorted by distance; unnamed elements are dropped."""
    fake_geo.geocode_result = geocode_result(CENTER_LAT, CENTER_LON, "Москва")
    fake_geo.places_result = [
        # ~470 m from centre — must come second after sorting.
        osm_place("Дальняя кофейня", 55.760, 37.620, amenity="cafe"),
        # Unnamed — must be filtered out entirely.
        osm_place(None, 55.7559, 37.6172, amenity="cafe"),
        # ~30 m from centre — must come first.
        osm_place("Ближняя кофейня", 55.756, 37.617, amenity="cafe"),
    ]

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )

    assert response.status_code == 200
    places = response.json()["places"]
    assert [p["name"] for p in places] == ["Ближняя кофейня", "Дальняя кофейня"]
    assert places[0]["distance_m"] < places[1]["distance_m"]


async def test_places_get_addresses_from_lookup(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """POIs without addr:* tags get an address from the provider lookup."""
    fake_geo.geocode_result = geocode_result(CENTER_LAT, CENTER_LON, "Москва")
    fake_geo.places_result = [
        # Own addr:* tags — lookup must not overwrite them.
        osm_place(
            "С адресом",
            55.756,
            37.617,
            element_id=10,
            amenity="cafe",
            **{"addr:street": "Тверская", "addr:housenumber": "1"},
        ),
        osm_place("Без адреса", 55.757, 37.618, element_id=20, amenity="cafe"),
    ]
    fake_geo.lookup_result = {"N20": "Тверская, 2"}

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )

    assert response.status_code == 200
    by_name = {p["name"]: p["address"] for p in response.json()["places"]}
    assert by_name["С адресом"] == "Тверская, 1"
    assert by_name["Без адреса"] == "Тверская, 2"


async def test_lookup_failure_degrades_to_missing_addresses(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Address lookup outage must not fail the search — names still work."""
    fake_geo.geocode_result = geocode_result(CENTER_LAT, CENTER_LON, "Москва")
    fake_geo.places_result = [
        osm_place("Кофейня", 55.756, 37.617, element_id=5, amenity="cafe")
    ]
    fake_geo.lookup_error = ExternalServiceError("Nominatim", "down")

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )

    assert response.status_code == 200
    assert response.json()["places"][0]["address"] is None


async def test_repeated_request_hits_cache_without_geo_calls(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """A repeated request for the same address is served from the cache."""
    fake_geo.geocode_result = geocode_result(CENTER_LAT, CENTER_LON, "Москва")
    fake_geo.places_result = [osm_place("Ближняя кофейня", 55.756, 37.617)]

    params = {"address": "Москва, Тверская 1", "niche_slug": "coffee"}
    first = await http_client.get("/api/v1/nearby", params=params)
    assert len(fake_geo.geocode_calls) == 1
    assert len(fake_geo.places_calls) == 1

    second = await http_client.get("/api/v1/nearby", params=params)
    assert second.status_code == 200
    assert second.json()["places"] == first.json()["places"]
    assert len(fake_geo.geocode_calls) == 1
    assert len(fake_geo.places_calls) == 1
