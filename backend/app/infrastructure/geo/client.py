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
    async def aclose(self) -> None:
        """Release the client resources (HTTP pool etc.)."""
