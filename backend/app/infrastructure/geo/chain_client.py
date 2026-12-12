"""Provider chain: ordered failover across geo clients (system boundary)."""

from collections.abc import Awaitable, Callable
from typing import TypeVar, cast

from app.domain.exceptions import ExternalServiceError
from app.infrastructure.geo.client import GeoSearchClient

T = TypeVar("T")


class GeoClientChain(GeoSearchClient):
    """Delegate to the first provider that answers; failures fall through.

    Each method tries clients in order: the first non-empty result wins.
    An ExternalServiceError hands the call to the next provider — and so
    does an empty answer, because a provider's category coverage can
    silently miss what another provider would find (e.g. Geoapify has no
    craft=builder category, Nominatim knows addresses Geoapify misses).
    The chain collapses to the single-client case when only one provider
    is configured.
    """

    def __init__(self, clients: list[GeoSearchClient]) -> None:
        """Wire the ordered provider list.

        Args:
            clients: Geo clients, most-preferred first.
        """
        self._clients = clients

    async def geocode(self, address: str) -> dict | None:
        """Resolve an address via the first reachable provider.

        Args:
            address: Free-form address.

        Returns:
            dict (lat, lon, display) or None on a provider miss.

        Raises:
            ExternalServiceError: Every provider failed.
        """
        return await self._call(lambda c: c.geocode(address))

    async def suggest(self, query: str, limit: int) -> list[dict]:
        """Autocomplete via the first reachable provider.

        Args:
            query: Partial address the user is typing.
            limit: Max candidates.

        Returns:
            Candidate dicts (lat, lon, display).

        Raises:
            ExternalServiceError: Every provider failed.
        """
        return await self._call(lambda c: c.suggest(query, limit))

    async def find_places(
        self,
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
        radius_m: int,
    ) -> list[dict]:
        """List businesses near the point via the first reachable provider.

        Args:
            lat: Latitude of the search centre.
            lon: Longitude of the search centre.
            tags: (key, value) OSM tag pairs of the category.
            radius_m: Search radius in metres.

        Returns:
            Raw elements with tags and coordinates.

        Raises:
            ExternalServiceError: Every provider failed.
        """
        return await self._call(
            lambda c: c.find_places(lat, lon, tags, radius_m)
        )

    async def fetch_pois(
        self, bbox: tuple[float, float, float, float], tags: list[tuple[str, str]]
    ) -> list[dict]:
        """Download POIs in a bbox via the first reachable provider.

        Args:
            bbox: Area as (south, west, north, east).
            tags: (key, value) OSM tag pairs of the niche.

        Returns:
            Normalised elements {lat, lon, osm_id, name, tags}.

        Raises:
            ExternalServiceError: Every provider failed.
        """
        return await self._call(lambda c: c.fetch_pois(bbox, tags))

    async def lookup_addresses(self, osm_ids: list[str]) -> dict[str, str]:
        """Resolve OSM-id addresses via the first provider supporting it.

        Args:
            osm_ids: Object ids in "N123" / "W123" / "R123" form.

        Returns:
            osm_id -> "street, number"; empty on no support anywhere.

        Raises:
            ExternalServiceError: Every provider failed.
        """
        if not osm_ids:
            return {}
        return await self._call(lambda c: c.lookup_addresses(osm_ids))

    async def _call(
        self, invoke: Callable[[GeoSearchClient], Awaitable[T]]
    ) -> T:
        """Run `invoke(client)` down the chain until one returns data.

        Args:
            invoke: Callable taking a client, returning an awaitable.

        Returns:
            First non-empty provider result; the last empty one when
            every provider answers empty.

        Raises:
            ExternalServiceError: Every client raised.
        """
        last_error: Exception | None = None
        empty_seen = False
        last_empty: T | None = None
        for client in self._clients:
            try:
                result = await invoke(client)
            except ExternalServiceError as exc:
                last_error = exc
                continue

            if result:
                return result
            empty_seen = True
            last_empty = result

        # An honest empty beats a failure further down the chain —
        # geocode's legitimate None must not collapse into a raise.
        if empty_seen:
            return cast(T, last_empty)
        raise ExternalServiceError("GeoChain", last_error)

    async def aclose(self) -> None:
        """Release every underlying client."""
        for client in self._clients:
            await client.aclose()
