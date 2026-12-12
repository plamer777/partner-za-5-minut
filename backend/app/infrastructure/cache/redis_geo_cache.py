"""Redis implementation of the geo response cache.

Entries are self-evicting: the key lives fresh_ttl + stale_ttl seconds
and Redis drops it afterwards — the database used to hold these blobs
forever. Freshness is a value-side timestamp so one key serves both
the fresh read and the degraded-mode stale fallback.
"""

import json
import time
from typing import Any

import redis.asyncio as redis

from app.core.settings import GEO_CACHE_KEY_PREFIX, Settings
from app.infrastructure.cache.client import GeoCacheStore
from app.infrastructure.cache.exceptions import CacheError


class RedisGeoCache(GeoCacheStore):
    """Redis-backed TTL cache for external geo-API responses."""

    def __init__(self, config: Settings, client: redis.Redis) -> None:
        """Wire the Redis client and TTL policy.

        Args:
            config: Settings carrying fresh and stale TTL days.
            client: Async Redis connection.
        """
        self._config = config
        self._client = client

    async def get_payload(self, cache_key: str) -> Any | None:
        """Read a cached payload while it is inside the fresh TTL.

        Args:
            cache_key: Normalized request key.

        Returns:
            Parsed payload or None on miss/expired fresh window.
        """
        entry = await self._read(cache_key)
        if entry is None:
            return None

        fresh_s = self._config.GEO_CACHE_TTL_DAYS * 86400
        if time.time() - entry["written_at"] > fresh_s:
            return None
        return entry["payload"]

    async def get_payload_stale(self, cache_key: str) -> Any | None:
        """Read a cached payload while the key still lives at all.

        Args:
            cache_key: Normalized request key.

        Returns:
            Parsed payload or None when the entry already evicted.
        """
        entry = await self._read(cache_key)
        return entry["payload"] if entry is not None else None

    async def put_payload(self, cache_key: str, payload: Any) -> None:
        """Store a payload with a value-side write timestamp.

        Args:
            cache_key: Normalized request key.
            payload: JSON-serializable external API response.
        """
        entry = {"written_at": time.time(), "payload": payload}
        retention_s = (
            self._config.GEO_CACHE_TTL_DAYS
            + self._config.GEO_CACHE_STALE_TTL_DAYS
        ) * 86400
        try:
            await self._client.set(
                GEO_CACHE_KEY_PREFIX + cache_key,
                json.dumps(entry, ensure_ascii=False),
                ex=retention_s,
            )
        except (redis.RedisError, TypeError, ValueError) as exc:
            raise CacheError("Redis", exc) from exc

    async def _read(self, cache_key: str) -> dict | None:
        """Fetch and unpack one cache entry.

        Args:
            cache_key: Normalized request key.

        Returns:
            {written_at, payload} or None on miss/corrupt value.
        """
        try:
            raw = await self._client.get(GEO_CACHE_KEY_PREFIX + cache_key)
        except redis.RedisError as exc:
            raise CacheError("Redis", exc) from exc
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CacheError("Redis", f"corrupt entry: {exc}") from exc

    async def aclose(self) -> None:
        """Release the Redis connection pool."""
        await self._client.aclose()
