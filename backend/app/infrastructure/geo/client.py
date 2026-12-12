"""Geo-search client contract (system boundary — external network)."""

from abc import ABC, abstractmethod


class GeoSearchClient(ABC):
    """Finds real businesses by address and category."""

    @abstractmethod
    async def geocode(self, address: str) -> dict | None:
        """Resolve an address string to coordinates.

        Args:
            address: Free-form address.

        Returns:
            dict (lat, lon, display) or None when the address misses.

        Raises:
            ExternalServiceError: Geocoder unreachable or erroring.
        """

    @abstractmethod
    async def suggest(self, query: str, limit: int) -> list[dict]:
        """Autocomplete address candidates for a free-form query.

        Args:
            query: Partial address the user is typing.
            limit: Max candidates.

        Returns:
            List of dicts (lat, lon, display), best match first.

        Raises:
            ExternalServiceError: Geocoder unreachable or erroring.
        """

    @abstractmethod
    async def find_places(
        self,
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
        radius_m: int,
    ) -> list[dict]:
        """List businesses near the point matching OSM tags.

        Args:
            lat: Latitude of the search centre.
            lon: Longitude of the search centre.
            tags: (key, value) OSM tag pairs of the category.
            radius_m: Search radius in metres.

        Returns:
            Raw elements with tags and coordinates.

        Raises:
            ExternalServiceError: Provider unreachable or erroring.
        """

    @abstractmethod
    async def fetch_pois(
        self, bbox: tuple[float, float, float, float], tags: list[tuple[str, str]]
    ) -> list[dict]:
        """Download every POI matching the tags inside a bounding box.

        Bulk retrieval for the nightly dataset refresh — unlike
        find_places (point+radius, capped), this must page until the
        box is exhausted.

        Args:
            bbox: Area as (south, west, north, east).
            tags: (key, value) OSM tag pairs of the niche.

        Returns:
            Normalised elements {lat, lon, osm_id, name, tags}.

        Raises:
            ExternalServiceError: Provider unreachable or erroring.
        """

    @abstractmethod
    async def lookup_addresses(self, osm_ids: list[str]) -> dict[str, str]:
        """Resolve short addresses for OSM objects by id.

        The provider computes addresses from spatial context (enclosing
        building/street), so this fills addresses for POIs that carry no
        addr:* tags of their own.

        Args:
            osm_ids: Object ids in "N123" / "W123" / "R123" form.

        Returns:
            osm_id -> "street, number" for resolvable objects.

        Raises:
            ExternalServiceError: Provider unreachable or erroring.
        """

    @abstractmethod
    async def aclose(self) -> None:
        """Release the client resources (HTTP pool etc.)."""
