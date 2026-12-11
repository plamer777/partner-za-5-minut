"""Tests for the /nearby endpoint: geo boundary is a scripted fake."""

import httpx

from app.domain.exceptions import ExternalServiceError
from tests.helpers.doubles import FakeGeoClient

GEOCODE_HIT = {"lat": 55.7558, "lon": 37.6173, "display": "Москва, Тверская 1"}
NAMED_PLACE = {
    "type": "node",
    "lat": 55.756,
    "lon": 37.617,
    "tags": {"name": "Ближняя кофейня", "amenity": "cafe"},
}
FAR_PLACE = {
    "type": "node",
    "lat": 55.76,
    "lon": 37.62,
    "tags": {"name": "Дальняя кофейня", "amenity": "cafe"},
}
UNNAMED_PLACE = {"type": "node", "lat": 55.7559, "lon": 37.6172, "tags": {"amenity": "cafe"}}


async def test_unknown_niche_returns_404_and_never_calls_geo(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Guard до эффекта: неизвестная ниша не трогает внешний API."""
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
    """Промах геокодера — 404; поиск мест при этом не вызывается."""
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
    """Отказ внешнего геокодера — 502, а не 500."""
    fake_geo.geocode_error = ExternalServiceError("nominatim down")

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )
    assert response.status_code == 502


async def test_overpass_failure_maps_to_502(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Отказ поиска рядом — 502."""
    fake_geo.geocode_result = GEOCODE_HIT
    fake_geo.places_error = ExternalServiceError("all mirrors down")

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )
    assert response.status_code == 502


async def test_places_sorted_by_distance_and_unnamed_filtered(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Места сортируются по дистанции; безымянные отсекаются."""
    fake_geo.geocode_result = GEOCODE_HIT
    fake_geo.places_result = [FAR_PLACE, UNNAMED_PLACE, NAMED_PLACE]

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )

    assert response.status_code == 200
    places = response.json()["places"]
    # NAMED_PLACE ближе FAR_PLACE к точке геокодинга; безымянный отсеян.
    assert [p["name"] for p in places] == ["Ближняя кофейня", "Дальняя кофейня"]
    assert places[0]["distance_m"] < places[1]["distance_m"]


async def test_repeated_request_hits_cache_without_geo_calls(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Повторный запрос по тому же адресу — из кэша, без вызовов API."""
    fake_geo.geocode_result = GEOCODE_HIT
    fake_geo.places_result = [NAMED_PLACE]

    params = {"address": "Москва, Тверская 1", "niche_slug": "coffee"}
    first = await http_client.get("/api/v1/nearby", params=params)
    assert len(fake_geo.geocode_calls) == 1
    assert len(fake_geo.places_calls) == 1

    second = await http_client.get("/api/v1/nearby", params=params)
    assert second.status_code == 200
    assert second.json()["places"] == first.json()["places"]
    assert len(fake_geo.geocode_calls) == 1
    assert len(fake_geo.places_calls) == 1
