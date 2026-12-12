"""Response cache contract: keyed payloads with a fresh/stale split."""

from abc import ABC, abstractmethod
from typing import Any


class GeoCacheStore(ABC):
    """TTL cache of external geo-API responses.

    Two reads exist on purpose: `get_payload` honours the fresh TTL,
    `get_payload_stale` serves an aged answer when every provider is
    down — degraded beats an error page.
    """

    @abstractmethod
    async def get_payload(self, cache_key: str) -> Any | None:
        """Read a cached payload if it is fresh.

        Args:
            cache_key: Normalized request key.

        Returns:
            Parsed payload or None on miss/expired TTL.
        """

    @abstractmethod
    async def get_payload_stale(self, cache_key: str) -> Any | None:
        """Read a cached payload ignoring the fresh TTL.

        Args:
            cache_key: Normalized request key.

        Returns:
            Parsed payload or None when nothing was ever cached.
        """

    @abstractmethod
    async def put_payload(self, cache_key: str, payload: Any) -> None:
        """Store a payload under the key.

        Args:
            cache_key: Normalized request key.
            payload: JSON-serializable external API response.
        """

    @abstractmethod
    async def aclose(self) -> None:
        """Release connections and resources."""
