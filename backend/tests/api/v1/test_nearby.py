"""Tests for the /nearby endpoint: geo boundary is a scripted fake."""

import httpx
from app.domain.exceptions import ExternalServiceError
from app.infrastructure.persistence.repositories import PoiRepository
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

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


async def test_suggest_returns_candidates_and_caches(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Autocomplete proxies the provider candidates; repeat hits cache."""
    fake_geo.suggest_result = [
        {"lat": 55.76, "lon": 37.61, "display": "Москва, Тверская, 1"},
        {"lat": 55.77, "lon": 37.62, "display": "Москва, Тверская, 2"},
    ]

    first = await http_client.get("/api/v1/nearby/suggest", params={"q": "тверская"})
    assert first.status_code == 200
    assert [s["display"] for s in first.json()["suggestions"]] == [
        "Москва, Тверская, 1",
        "Москва, Тверская, 2",
    ]

    second = await http_client.get("/api/v1/nearby/suggest", params={"q": "тверская"})
    assert second.json()["suggestions"] == first.json()["suggestions"]
    assert len(fake_geo.suggest_calls) == 1


async def test_suggest_short_query_is_rejected_by_schema(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Queries under 3 chars are schema-422 and never reach the provider."""
    response = await http_client.get("/api/v1/nearby/suggest", params={"q": "мо"})
    assert response.status_code == 422
    assert len(fake_geo.suggest_calls) == 0


async def test_nearby_by_coords_skips_geocoding(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """A picked suggestion's lat/lon goes straight to the places search."""
    fake_geo.places_result = [
        osm_place("Кофейня рядом", 55.756, 37.617, amenity="cafe")
    ]

    response = await http_client.get(
        "/api/v1/nearby",
        params={
            "lat": CENTER_LAT,
            "lon": CENTER_LON,
            "display": "Москва, Тверская, 1",
            "niche_slug": "coffee",
        },
    )

    assert response.status_code == 200
    assert response.json()["resolved_address"] == "Москва, Тверская, 1"
    assert len(fake_geo.geocode_calls) == 0
    assert len(fake_geo.places_calls) == 1


async def test_nearby_without_address_or_coords_is_422(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Neither address nor a full coordinate set → validation 422."""
    response = await http_client.get(
        "/api/v1/nearby", params={"niche_slug": "coffee"}
    )
    assert response.status_code == 422
    assert len(fake_geo.places_calls) == 0


async def test_places_carry_open_contacts_from_osm_tags(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """contact:* and plain contact tags surface on the found place."""
    fake_geo.geocode_result = geocode_result(CENTER_LAT, CENTER_LON, "Москва")
    fake_geo.places_result = [
        osm_place(
            "Связная кофейня",
            55.756,
            37.617,
            amenity="cafe",
            **{
                "contact:phone": "+7 495 111-22-33",
                "website": "https://coffee.example",
                "contact:email": "hi@coffee.example",
                "contact:telegram": "@coffee",
            },
        ),
        osm_place("Тихая кофейня", 55.757, 37.618, amenity="cafe"),
    ]

    response = await http_client.get(
        "/api/v1/nearby", params={"address": "Москва", "niche_slug": "coffee"}
    )

    assert response.status_code == 200
    by_name = {p["name"]: p for p in response.json()["places"]}
    talkative = by_name["Связная кофейня"]
    assert talkative["phone"] == "+7 495 111-22-33"
    assert talkative["website"] == "https://coffee.example"
    assert talkative["email"] == "hi@coffee.example"
    assert talkative["telegram"] == "@coffee"
    assert by_name["Тихая кофейня"]["phone"] is None


async def test_covered_city_answers_from_local_poi_table(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
    test_engine: AsyncEngine,
) -> None:
    """Inside a covered city the nightly POI table answers — no Overpass."""
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        await PoiRepository(session).replace_pois(
            "moscow",
            "coffee",
            [
                {
                    "lat": CENTER_LAT + 0.001,
                    "lon": CENTER_LON + 0.001,
                    "osm_id": "N1",
                    "name": "Локальная кофейня",
                    "tags": {
                        "amenity": "cafe",
                        "name": "Локальная кофейня",
                        "addr:street": "Тверская",
                        "addr:housenumber": "5",
                        "contact:phone": "+7 495 000-00-01",
                    },
                },
                # Unnamed row stays measurement material, not a result.
                {"lat": CENTER_LAT, "lon": CENTER_LON, "osm_id": "N2"},
                # ~3 km north — outside the 700 m radius.
                {
                    "lat": CENTER_LAT + 0.03,
                    "lon": CENTER_LON,
                    "osm_id": "N3",
                    "name": "Далёкая кофейня",
                    "tags": {"amenity": "cafe", "name": "Далёкая кофейня"},
                },
            ],
        )

    response = await http_client.get(
        "/api/v1/nearby",
        params={
            "lat": CENTER_LAT,
            "lon": CENTER_LON,
            "display": "Москва, Тверская, 1",
            "niche_slug": "coffee",
        },
    )

    assert response.status_code == 200
    places = response.json()["places"]
    assert [p["name"] for p in places] == ["Локальная кофейня"]
    assert places[0]["address"] == "Тверская, 5"
    assert places[0]["phone"] == "+7 495 000-00-01"
    assert len(fake_geo.places_calls) == 0
    assert len(fake_geo.lookup_calls) == 0


async def test_legacy_bare_coordinate_rows_fall_back_to_overpass(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
    test_engine: AsyncEngine,
) -> None:
    """Old coordinate-only rows are not answers — Overpass still runs."""
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        await PoiRepository(session).replace_pois(
            "moscow",
            "coffee",
            [{"lat": CENTER_LAT + 0.001, "lon": CENTER_LON + 0.001}],
        )
    fake_geo.places_result = [
        osm_place("Кофейня из сети", CENTER_LAT, CENTER_LON, amenity="cafe")
    ]

    response = await http_client.get(
        "/api/v1/nearby",
        params={
            "lat": CENTER_LAT,
            "lon": CENTER_LON,
            "display": "Москва, Тверская, 1",
            "niche_slug": "coffee",
        },
    )

    assert response.status_code == 200
    assert [p["name"] for p in response.json()["places"]] == ["Кофейня из сети"]
    assert len(fake_geo.places_calls) == 1


async def test_stale_poi_set_falls_back_to_provider(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
    test_engine: AsyncEngine,
) -> None:
    """POI rows past the local TTL stop answering — providers run.

    niche_pois has no per-row expiry; when the refresh job stalls the
    local path must not silently serve aged data forever.
    """
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession)
    async with session_factory() as session:
        await PoiRepository(session).replace_pois(
            "moscow",
            "coffee",
            [
                {
                    "lat": CENTER_LAT + 0.001,
                    "lon": CENTER_LON + 0.001,
                    "osm_id": "N1",
                    "name": "Устаревшая кофейня",
                    "tags": {"amenity": "cafe", "name": "Устаревшая кофейня"},
                }
            ],
        )
        # Push the set past POI_LOCAL_TTL_HOURS (72 h).
        await session.exec(
            text(
                "UPDATE niche_pois SET fetched_at = fetched_at - interval '4 days'"
            )
        )
        await session.commit()
    fake_geo.places_result = [
        osm_place("Свежая кофейня", CENTER_LAT, CENTER_LON, amenity="cafe")
    ]

    response = await http_client.get(
        "/api/v1/nearby",
        params={
            "lat": CENTER_LAT,
            "lon": CENTER_LON,
            "display": "Москва, Тверская, 1",
            "niche_slug": "coffee",
        },
    )

    assert response.status_code == 200
    assert [p["name"] for p in response.json()["places"]] == ["Свежая кофейня"]
    assert len(fake_geo.places_calls) == 1


async def test_uncovered_point_uses_overpass(
    http_client: httpx.AsyncClient,
    fake_geo: FakeGeoClient,
) -> None:
    """Outside every covered city the live provider path still runs."""
    fake_geo.places_result = [
        osm_place("Уфимская кофейня", 54.740, 55.970, amenity="cafe")
    ]

    response = await http_client.get(
        "/api/v1/nearby",
        params={
            "lat": 54.7388,
            "lon": 55.9721,
            "display": "Уфа, Ленина, 1",
            "niche_slug": "coffee",
        },
    )

    assert response.status_code == 200
    assert [p["name"] for p in response.json()["places"]] == ["Уфимская кофейня"]
    assert len(fake_geo.places_calls) == 1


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
