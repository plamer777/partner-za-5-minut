"""Repositories own SQL access; services work only through them."""

import json
from datetime import timedelta, timezone
from typing import Any

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.settings import settings
from app.infrastructure.persistence.models import (
    FitMechanic,
    GeoCache,
    Mechanic,
    Niche,
    PartnerFit,
    Proposal,
    utcnow,
)


class CatalogRepository:
    """Чтение справочника: ниши, связки, механики."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Открытая async-сессия запроса/операции.
        """
        self._session = session

    async def list_niches(self) -> list[Niche]:
        """Return all niches in curated order.

        Returns:
            Ниши в порядке сидирования (каталожный порядок).
        """
        result = await self._session.exec(select(Niche).order_by(Niche.id))
        return list(result.all())

    async def get_niche(self, niche_id: int) -> Niche | None:
        """Fetch a niche by primary key.

        Args:
            niche_id: PK ниши.

        Returns:
            Ниша или None.
        """
        return await self._session.get(Niche, niche_id)

    async def find_niche(self, slug: str) -> Niche | None:
        """Find a niche by slug.

        Args:
            slug: Строковый идентификатор ниши.

        Returns:
            Ниша или None, если slug неизвестен.
        """
        result = await self._session.exec(select(Niche).where(Niche.slug == slug))
        return result.first()

    async def find_partner_fit(
        self, from_niche_id: int, to_niche_id: int
    ) -> PartnerFit | None:
        """Find the synergy record for a niche pair.

        Args:
            from_niche_id: ID исходной ниши.
            to_niche_id: ID ниши партнёра.

        Returns:
            PartnerFit или None, если пары нет в матрице.
        """
        result = await self._session.exec(
            select(PartnerFit).where(
                PartnerFit.from_niche_id == from_niche_id,
                PartnerFit.to_niche_id == to_niche_id,
            )
        )
        return result.first()

    async def list_partner_fits(
        self, from_niche_id: int
    ) -> list[tuple[PartnerFit, Niche]]:
        """List partner niches for a niche, best first.

        Args:
            from_niche_id: ID исходной ниши.

        Returns:
            Пары (PartnerFit, ниша-партнёр) по убыванию score.
        """
        result = await self._session.exec(
            select(PartnerFit, Niche)
            .join(Niche, PartnerFit.to_niche_id == Niche.id)
            .where(PartnerFit.from_niche_id == from_niche_id)
            .order_by(PartnerFit.score.desc())
        )
        return [(fit, niche) for fit, niche in result.all()]

    async def get_mechanic(self, mechanic_id: int) -> Mechanic | None:
        """Fetch a mechanic by primary key.

        Args:
            mechanic_id: PK механики.

        Returns:
            Механика или None.
        """
        return await self._session.get(Mechanic, mechanic_id)

    async def find_mechanic(self, slug: str) -> Mechanic | None:
        """Find a mechanic by slug.

        Args:
            slug: Строковый идентификатор механики.

        Returns:
            Механика или None.
        """
        result = await self._session.exec(
            select(Mechanic).where(Mechanic.slug == slug)
        )
        return result.first()

    async def list_fit_mechanics(self, partner_fit_id: int) -> list[Mechanic]:
        """List mechanics recommended for a niche pair.

        Args:
            partner_fit_id: ID записи синергии.

        Returns:
            Механики связки в порядке сидирования.
        """
        result = await self._session.exec(
            select(Mechanic)
            .join(FitMechanic, FitMechanic.mechanic_id == Mechanic.id)
            .where(FitMechanic.partner_fit_id == partner_fit_id)
            .order_by(FitMechanic.id)
        )
        return list(result.all())

    async def find_fit_mechanic(
        self, partner_fit_id: int, mechanic_id: int
    ) -> FitMechanic | None:
        """Find the fit-mechanic link carrying the pitch template.

        Args:
            partner_fit_id: ID записи синергии.
            mechanic_id: ID механики.

        Returns:
            FitMechanic или None.
        """
        result = await self._session.exec(
            select(FitMechanic).where(
                FitMechanic.partner_fit_id == partner_fit_id,
                FitMechanic.mechanic_id == mechanic_id,
            )
        )
        return result.first()


class ProposalRepository:
    """Persistence предложений о партнёрстве."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Открытая async-сессия запроса/операции.
        """
        self._session = session

    async def save(self, proposal: Proposal) -> Proposal:
        """Persist a new proposal.

        Args:
            proposal: Заполненная запись предложения.

        Returns:
            Запись после commit с присвоенными полями.
        """
        self._session.add(proposal)
        await self._session.commit()
        await self._session.refresh(proposal)
        return proposal

    async def get_by_id(self, proposal_id: str) -> Proposal | None:
        """Fetch a proposal by public id.

        Args:
            proposal_id: Публичный идентификатор предложения.

        Returns:
            Proposal или None.
        """
        return await self._session.get(Proposal, proposal_id)

    async def register_view(self, proposal: Proposal) -> Proposal:
        """Increment the view counter of a proposal.

        Args:
            proposal: Открытая запись предложения.

        Returns:
            Запись с обновлённым счётчиком.
        """
        proposal.views += 1
        self._session.add(proposal)
        await self._session.commit()
        await self._session.refresh(proposal)
        return proposal


class GeoCacheRepository:
    """Кэш ответов внешних geo-API с TTL."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Открытая async-сессия запроса/операции.
        """
        self._session = session

    async def get_payload(self, cache_key: str) -> Any | None:
        """Read a cached payload if it is fresh.

        Args:
            cache_key: Нормализованный ключ запроса.

        Returns:
            Распарсенный payload или None при промахе/истёкшем TTL.
        """
        result = await self._session.exec(
            select(GeoCache).where(GeoCache.cache_key == cache_key)
        )
        row = result.first()
        if row is None:
            return None

        age = utcnow() - row.created_at.replace(tzinfo=timezone.utc)
        if age > timedelta(days=settings.GEO_CACHE_TTL_DAYS):
            await self._session.delete(row)
            await self._session.commit()
            return None

        return json.loads(row.payload)

    async def put_payload(self, cache_key: str, payload: Any) -> None:
        """Upsert a cached payload.

        Args:
            cache_key: Нормализованный ключ запроса.
            payload: JSON-сериализуемый ответ внешнего API.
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
