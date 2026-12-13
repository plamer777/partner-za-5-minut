"""Builders for test payloads: values stay visible at the call site."""

import io

from PIL import Image


def proposal_body(**overrides: str) -> dict:
    """Build a valid POST /proposals body; assert-relevant fields are explicit.

    Args:
        **overrides: Any body fields to override.

    Returns:
        Request body dict.
    """
    body = {
        "from_slug": "salon",
        "to_slug": "coffee",
        "mechanic_slug": "gift-check",
        "to_business_name": "Beans",
        "author_name": "Анна",
        "from_business_name": "Ласка",
        "contacts": [{"type": "phone", "value": "+7 900 111-22-33"}],
        "offer_text": "скидка 10% на любую услугу",
    }
    body.update(overrides)
    return body


def tiny_png() -> bytes:
    """Build a real 8x8 PNG for logo upload tests.

    Returns:
        PNG bytes Pillow can decode.
    """
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (180, 100, 50)).save(buffer, format="PNG")
    return buffer.getvalue()


def geocode_result(lat: float, lon: float, display: str) -> dict:
    """Build a geocoder hit.

    Args:
        lat: Latitude.
        lon: Longitude.
        display: Resolved address line.

    Returns:
        Geo result dict as returned by the client contract.
    """
    return {"lat": lat, "lon": lon, "display": display}


def osm_place(
    name: str | None, lat: float, lon: float, element_id: int = 1, **tags: str
) -> dict:
    """Build a raw Overpass element.

    Args:
        name: POI name; None produces an unnamed element.
        lat: Element latitude.
        lon: Element longitude.
        element_id: OSM id (needed by the address lookup path).
        **tags: Extra OSM tags (amenity, shop, ...).

    Returns:
        Overpass-like element dict.
    """
    element_tags = dict(tags)
    if name is not None:
        element_tags["name"] = name
    return {
        "type": "node",
        "id": element_id,
        "lat": lat,
        "lon": lon,
        "tags": element_tags,
    }
