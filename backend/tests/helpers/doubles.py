"""Test doubles for system boundaries: the geo-search client.

The double holds the `GeoSearchClient` contract: every call is recorded,
the answer is scripted inside the test, failures are injected as errors.
"""

from app.infrastructure.geo.client import GeoSearchClient


class FakeGeoClient(GeoSearchClient):
    """Scripted geo provider: canned geocode/places results, recorded calls."""

    def __init__(self) -> None:
        """Start with an empty script and call log."""
        self.geocode_result: dict | None = None
        self.geocode_error: Exception | None = None
        self.places_result: list[dict] = []
        self.places_error: Exception | None = None
        self.lookup_result: dict[str, str] = {}
        self.lookup_error: Exception | None = None
        self.geocode_calls: list[str] = []
        self.places_calls: list[tuple[float, float, list[tuple[str, str]], int]] = []
        self.lookup_calls: list[list[str]] = []
        self.closed = False

    async def geocode(self, address: str) -> dict | None:
        """Return the scripted geocode result, recording the call.

        Args:
            address: Address from the request.

        Returns:
            Scripted result or None.

        Raises:
            Exception: Scripted error.
        """
        self.geocode_calls.append(address)
        if self.geocode_error is not None:
            raise self.geocode_error
        return self.geocode_result

    async def find_places(
        self,
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
        radius_m: int,
    ) -> list[dict]:
        """Return scripted elements, recording the call.

        Args:
            lat: Centre latitude.
            lon: Centre longitude.
            tags: OSM category tags.
            radius_m: Search radius.

        Returns:
            Scripted element list.

        Raises:
            Exception: Scripted error.
        """
        self.places_calls.append((lat, lon, list(tags), radius_m))
        if self.places_error is not None:
            raise self.places_error
        return self.places_result

    async def lookup_addresses(self, osm_ids: list[str]) -> dict[str, str]:
        """Return scripted osm_id -> address mapping, recording the call.

        Args:
            osm_ids: Ids requested for address resolution.

        Returns:
            Scripted mapping.

        Raises:
            Exception: Scripted error.
        """
        self.lookup_calls.append(list(osm_ids))
        if self.lookup_error is not None:
            raise self.lookup_error
        return self.lookup_result

    async def aclose(self) -> None:
        """Record that the client was closed."""
        self.closed = True
