"""Test doubles for system boundaries: geo, cache, storage, telegram.

Each double holds its boundary contract: every call is recorded, the
answer is scripted inside the test, failures are injected as errors.
"""

from typing import Any

from app.infrastructure.cache.client import GeoCacheStore
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.storage.client import ObjectStorage
from app.infrastructure.storage.exceptions import StorageObjectMissing
from app.infrastructure.telegram.exceptions import TelegramSendError
from app.infrastructure.telegram.sender import TelegramSender


class FakeGeoClient(GeoSearchClient):
    """Scripted geo provider: canned geocode/places results, recorded calls."""

    def __init__(self) -> None:
        """Start with an empty script and call log."""
        self.geocode_result: dict | None = None
        self.geocode_error: Exception | None = None
        self.suggest_result: list[dict] = []
        self.suggest_error: Exception | None = None
        self.places_result: list[dict] = []
        self.places_error: Exception | None = None
        self.fetch_pois_result: list[dict] = []
        self.fetch_pois_error: Exception | None = None
        self.lookup_result: dict[str, str] = {}
        self.lookup_error: Exception | None = None
        self.geocode_calls: list[str] = []
        self.suggest_calls: list[str] = []
        self.places_calls: list[tuple[float, float, list[tuple[str, str]], int]] = []
        self.fetch_pois_calls: list[tuple[tuple, list[tuple[str, str]]]] = []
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

    async def suggest(self, query: str, limit: int) -> list[dict]:
        """Return scripted suggestion results, recording the call.

        Args:
            query: Partial address from the request.
            limit: Max candidates (ignored by the script).

        Returns:
            Scripted suggestions.

        Raises:
            Exception: Scripted error.
        """
        self.suggest_calls.append(query)
        if self.suggest_error is not None:
            raise self.suggest_error
        return self.suggest_result[:limit]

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

    async def fetch_pois(
        self, bbox: tuple[float, float, float, float], tags: list[tuple[str, str]]
    ) -> list[dict]:
        """Return scripted POI elements, recording the call.

        Args:
            bbox: Area as (south, west, north, east).
            tags: OSM category tags.

        Returns:
            Scripted element list.

        Raises:
            Exception: Scripted error.
        """
        self.fetch_pois_calls.append((bbox, list(tags)))
        if self.fetch_pois_error is not None:
            raise self.fetch_pois_error
        return self.fetch_pois_result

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


class MemoryGeoCache(GeoCacheStore):
    """In-memory response cache: same contract, no Redis needed.

    Fresh/stale reads both hit the dict — test TTL behaviour is exercised
    through the service layer, not the double.
    """

    def __init__(self) -> None:
        """Start with an empty store."""
        self.entries: dict[str, Any] = {}
        self.closed = False

    async def get_payload(self, cache_key: str) -> Any | None:
        """Return the stored payload or None.

        Args:
            cache_key: Normalized request key.

        Returns:
            Stored payload.
        """
        return self.entries.get(cache_key)

    async def get_payload_stale(self, cache_key: str) -> Any | None:
        """Return the stored payload regardless of age.

        Args:
            cache_key: Normalized request key.

        Returns:
            Stored payload.
        """
        return self.entries.get(cache_key)

    async def put_payload(self, cache_key: str, payload: Any) -> None:
        """Store the payload under the key.

        Args:
            cache_key: Normalized request key.
            payload: Payload to remember.
        """
        self.entries[cache_key] = payload

    async def aclose(self) -> None:
        """Record that the cache was closed."""
        self.closed = True


class FakeStorage(ObjectStorage):
    """In-memory object storage: records puts, serves gets from a dict."""

    def __init__(self) -> None:
        """Start with an empty bucket and call log."""
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.put_calls: list[tuple[str, int]] = []
        self.closed = False

    async def ensure_bucket(self) -> None:
        """Nothing to provision in memory."""

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store bytes under the key, recording the call.

        Args:
            key: Object key.
            data: Payload.
            content_type: MIME type.
        """
        self.put_calls.append((key, len(data)))
        self.objects[key] = (data, content_type)

    async def get(self, key: str) -> tuple[bytes, str]:
        """Return the stored object or fail like the provider.

        Args:
            key: Object key.

        Returns:
            (payload, content_type).

        Raises:
            StorageObjectMissing: Missing key.
        """
        if key not in self.objects:
            raise StorageObjectMissing(key)
        return self.objects[key]

    async def aclose(self) -> None:
        """Record that the storage was closed."""
        self.closed = True


class FakeTelegramSender(TelegramSender):
    """Captures outbound bot messages; a scripted flag fails them."""

    def __init__(self) -> None:
        """Start with an empty outbox — no HTTP client is needed."""
        self.sent: list[tuple[int, str]] = []
        self.fail = False
        self.verified = True
        self.closed = False

    async def send(self, chat_id: int, text: str) -> None:
        """Record or reject the message.

        Args:
            chat_id: Target chat.
            text: HTML body.

        Raises:
            TelegramSendError: Scripted delivery failure.
        """
        if self.fail:
            raise TelegramSendError(chat_id, RuntimeError("api down"))
        self.sent.append((chat_id, text))

    async def verify(self) -> bool:
        """Answer the startup probe with the scripted flag.

        Returns:
            Scripted reachability — True unless a test fails the bot.
        """
        return self.verified

    async def aclose(self) -> None:
        """Record that the sender was closed."""
        self.closed = True
