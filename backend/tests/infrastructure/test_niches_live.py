"""Live smoke check: every NICHE_OSM_TAGS mapping works against real Overpass.

Not part of the default suite — run explicitly:

    uv run pytest -m live

Each niche queries a dense Moscow centre point with a wide radius and must
return at least one element: an empty list means the tag mapping is wrong,
an exception means every Overpass mirror rejected the query.
"""

import pytest
from app.core.settings import NICHE_OSM_TAGS, Settings
from app.infrastructure.geo.osm_client import OsmClient

# Central Moscow — every mapped category exists within 1.5 km of it.
LIVE_POINT = (55.7558, 37.6173)
LIVE_RADIUS_M = 1500

pytestmark = pytest.mark.live


@pytest.mark.parametrize("niche_slug", sorted(NICHE_OSM_TAGS))
async def test_niche_tags_return_places_live(niche_slug: str) -> None:
    """The niche's tag set must yield real POIs around the live point."""
    client = OsmClient(Settings())
    try:
        elements = await client.find_places(
            *LIVE_POINT, NICHE_OSM_TAGS[niche_slug], LIVE_RADIUS_M
        )
    finally:
        await client.aclose()

    named = [e for e in elements if (e.get("tags") or {}).get("name")]
    assert named, f"{niche_slug}: 0 named POIs — check NICHE_OSM_TAGS mapping"
