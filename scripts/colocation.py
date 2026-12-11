"""Measure real co-location of niche pairs via OpenStreetMap.

For each catalog pair (from → to) the script answers: "in what share of
cases does a from-business have a to-business within RADIUS m?" — an
objective proxy for shared foot traffic. Run:

    uv run python scripts/colocation.py

Output: docs/colocation.json + a printed table.
"""

import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.settings import NICHE_OSM_TAGS
from app.infrastructure.persistence.seeding import CATALOG_PATH

OVERPASS_URLS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "partner-za-5-minut-colocation/1.0"


class OverpassUnavailableError(RuntimeError):
    """All Overpass mirrors refused or returned malformed data."""


RADIUS_M = 300
REQUEST_PAUSE_S = 2.0
QUERY_ATTEMPTS = 4
RETRY_PAUSE_S = 15.0
# (south, west, north, east)
CITIES = {
    "moscow": (55.55, 37.3, 55.95, 37.95),
    "ekb": (56.7, 60.35, 56.95, 60.85),
}


def overpass(query: str) -> list[dict]:
    """Run an Overpass query with mirror fallback.

    Args:
        query: Overpass QL source.

    Returns:
        Parsed `elements` list.
    """
    last_error: Exception | None = None
    for attempt in range(QUERY_ATTEMPTS):
        for url in OVERPASS_URLS:
            try:
                with httpx.Client(timeout=120) as client:
                    resp = client.post(
                        url,
                        content=f"data={query}",
                        headers={
                            "Content-Type": "application/x-www-form-urlencoded",
                            "User-Agent": USER_AGENT,
                        },
                    )
                resp.raise_for_status()
                return resp.json()["elements"]
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                continue
        if attempt < QUERY_ATTEMPTS - 1:
            time.sleep(RETRY_PAUSE_S)
    raise OverpassUnavailableError(last_error) from last_error


def tag_filter(tags: list[tuple[str, str]], bbox: tuple) -> str:
    """Render OSM tag selectors for a niche inside a bbox.

    Args:
        tags: (key, value) pairs.
        bbox: City bbox (s, w, n, e).

    Returns:
        Overpass selector union string.
    """
    box = f"({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]})"
    return "".join(f'nwr["{k}"="{v}"]{box};' for k, v in tags)


def count_near(from_slug: str, to_slug: str, bbox: tuple) -> int:
    """Count from-POIs that have at least one to-POI within RADIUS_M.

    Args:
        from_slug: Source niche slug.
        to_slug: Partner niche slug.
        bbox: City bbox (s, w, n, e).

    Returns:
        Element count reported by `out count`.
    """
    query = f"""
[out:json][timeout:120];
({tag_filter(NICHE_OSM_TAGS[from_slug], bbox)})->.src;
({tag_filter(NICHE_OSM_TAGS[to_slug], bbox)})->.dst;
nwr.src(around.dst:{RADIUS_M});
out count;
"""
    elements = overpass(query)
    return int(elements[0]["tags"]["total"]) if elements else 0


def count_all(slug: str, bbox: tuple) -> int:
    """Count all POIs of a niche in the bbox.

    Args:
        slug: Niche slug.
        bbox: City bbox.

    Returns:
        Element count.
    """
    query = f"""
[out:json][timeout:120];
({tag_filter(NICHE_OSM_TAGS[slug], bbox)});
out count;
"""
    elements = overpass(query)
    return int(elements[0]["tags"]["total"]) if elements else 0


def main() -> None:
    """Run the measurement over both cities and write the report."""
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    pairs = [(f["from"], f["to"]) for f in catalog["fits"]]

    out = Path(__file__).resolve().parents[1] / "docs" / "colocation.json"
    report: dict[str, dict] = {}
    if out.exists():
        report = json.loads(out.read_text(encoding="utf-8"))
    totals: dict[tuple[str, str], int] = {}
    for city, bbox in CITIES.items():
        print(f"=== {city} ===")
        for from_slug, to_slug in pairs:
            if from_slug not in NICHE_OSM_TAGS or to_slug not in NICHE_OSM_TAGS:
                continue
            pair_key = f"{from_slug}->{to_slug}"
            if city in report.get(pair_key, {}):
                continue
            key = (city, from_slug)
            if key not in totals:
                totals[key] = count_all(from_slug, bbox)
                time.sleep(REQUEST_PAUSE_S)
            total = totals[key]
            if total == 0:
                continue
            near = count_near(from_slug, to_slug, bbox)
            pct = round(100 * near / total)
            print(f"{from_slug} → {to_slug}: {near}/{total} = {pct}%")
            report[pair_key] = report.get(pair_key, {}) | {
                city: {"total": total, "near": near, "pct": pct}
            }
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
            time.sleep(REQUEST_PAUSE_S)

    out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"written: {out}")


if __name__ == "__main__":
    main()
