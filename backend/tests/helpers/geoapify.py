"""Scripted Geoapify transports for geo-client tests.

Doubles live on the system boundary: a MockTransport handler answers the
exact Geoapify calls the client emits, so tests cover request shape and
category mapping without the network or an API key.
"""

import httpx
from app.core.settings import Settings, settings
from app.infrastructure.geo.geoapify_client import GeoapifyClient


def geoapify_client(handler, config: Settings | None = None) -> GeoapifyClient:
    """Build a GeoapifyClient over a scripted transport.

    Args:
        handler: MockTransport handler deciding every reply.
        config: Settings override; defaults to the app settings with a
            dummy key so the client initialises.

    Returns:
        Client that never touches the network.
    """
    base = config or settings
    resolved = base.model_copy(update={"GEOAPIFY_API_KEY": "test-key"})
    return GeoapifyClient(
        resolved,
        http_client=httpx.AsyncClient(
            transport=httpx.MockTransport(handler), timeout=5.0
        ),
    )


def geoapify_feature(
    osm_id: int, name: object = "Кофе и точка", tag: str = "cafe"
) -> dict:
    """One GeoJSON feature carrying OSM tags in datasource.raw.

    Args:
        osm_id: OSM id of the feature.
        name: Value for raw.name (may arrive non-string).
        tag: amenity tag value.

    Returns:
        Geoapify-shaped places feature.
    """
    return {
        "properties": {
            "name": name,
            "lat": 55.756,
            "lon": 37.617,
            "datasource": {
                "raw": {
                    "osm_type": "n",
                    "osm_id": osm_id,
                    "name": name,
                    "amenity": tag,
                }
            },
        }
    }


def places_reply(request: httpx.Request) -> httpx.Response:
    """Answer /v2/places with one GeoJSON feature carrying OSM tags.

    Args:
        request: Captured request — assertions cover the query shape.

    Returns:
        FeatureCollection holding OSM tags in datasource.raw.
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
