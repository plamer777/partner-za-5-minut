"""Repository over the geo provider response cache."""

import json
from datetime import UTC, timedelta
from typing import Any

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.settings import settings
from app.infrastructure.persistence.models import GeoCache, utcnow


class GeoCacheRepository:
    """TTL cache of external geo-API responses."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Open async session of the request/operation.
        """
        self._session = session

    async def get_payload(self, cache_key: str) -> Any | None:
        """Read a cached payload if it is fresh.

        Args:
            cache_key: Normalized request key.

        Returns:
            Parsed payload or None on miss/expired TTL.
        """
        result = await self._session.exec(
            select(GeoCache).where(GeoCache.cache_key == cache_key)
        )
        row = result.first()
        if row is None:
            return None

        age = utcnow() - row.created_at.replace(tzinfo=UTC)
        if age > timedelta(days=settings.GEO_CACHE_TTL_DAYS):
            await self._session.delete(row)
            await self._session.commit()
            return None

        return json.loads(row.payload)

    async def get_payload_stale(self, cache_key: str) -> Any | None:
        """Read a cached payload ignoring TTL — the degraded-mode fallback.

        Args:
            cache_key: Normalized request key.

        Returns:
            Parsed payload or None when nothing was ever cached.
        """
        result = await self._session.exec(
            select(GeoCache).where(GeoCache.cache_key == cache_key)
        )
        row = result.first()
        return json.loads(row.payload) if row is not None else None

    async def put_payload(self, cache_key: str, payload: Any) -> None:
        """Upsert a cached payload.

        Args:
            cache_key: Normalized request key.
            payload: JSON-serializable external API response.
        """
        result = await self._session.exec(
            select(GeoCache).where(GeoCache.cache_key == cache_key)
        )
        row = result.first()
        if row is None:
            row = GeoCache(cache_key=cache_key)

        row.payload = json.dumps(payload, ensure_ascii=False)
        row.created_at = utcnow()
        self._session.add(row)
        await self._session.commit()
