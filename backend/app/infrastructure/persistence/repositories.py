"""Repositories own SQL access; services work only through them."""

import json
from datetime import UTC, timedelta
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
    """Read access to the catalog: niches, fits, mechanics."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Open async session of the request/operation.
        """
        self._session = session

    async def list_niches(self) -> list[Niche]:
        """Return all niches in curated order.

        Returns:
            Niches in seeding (catalog) order.
        """
        result = await self._session.exec(select(Niche).order_by(Niche.id))
        return list(result.all())

    async def get_niche(self, niche_id: int) -> Niche | None:
        """Fetch a niche by primary key.

        Args:
            niche_id: Niche PK.

        Returns:
            The niche or None.
        """
        return await self._session.get(Niche, niche_id)

    async def find_niche(self, slug: str) -> Niche | None:
        """Find a niche by slug.

        Args:
            slug: String identifier of the niche.

        Returns:
            The niche or None when the slug is unknown.
        """
        result = await self._session.exec(select(Niche).where(Niche.slug == slug))
        return result.first()

    async def find_partner_fit(
        self, from_niche_id: int, to_niche_id: int
    ) -> PartnerFit | None:
        """Find the synergy record for a niche pair.

        Args:
            from_niche_id: Source niche id.
            to_niche_id: Partner niche id.

        Returns:
            PartnerFit or None when the pair is not in the matrix.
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
            from_niche_id: Source niche id.

        Returns:
            (PartnerFit, partner niche) pairs sorted by score desc.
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
            mechanic_id: Mechanic PK.

        Returns:
            The mechanic or None.
        """
        return await self._session.get(Mechanic, mechanic_id)

    async def find_mechanic(self, slug: str) -> Mechanic | None:
        """Find a mechanic by slug.

        Args:
            slug: String identifier of the mechanic.

        Returns:
            The mechanic or None.
        """
        result = await self._session.exec(
            select(Mechanic).where(Mechanic.slug == slug)
        )
        return result.first()

    async def list_fit_mechanics(self, partner_fit_id: int) -> list[Mechanic]:
        """List mechanics recommended for a niche pair.

        Args:
            partner_fit_id: Synergy record id.

        Returns:
            Pair mechanics in seeding order.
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
            partner_fit_id: Synergy record id.
            mechanic_id: Mechanic id.

        Returns:
            FitMechanic or None.
        """
        result = await self._session.exec(
            select(FitMechanic).where(
                FitMechanic.partner_fit_id == partner_fit_id,
                FitMechanic.mechanic_id == mechanic_id,
            )
        )
        return result.first()


class ProposalRepository:
    """Persistence of partnership proposals."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session.

        Args:
            session: Open async session of the request/operation.
        """
        self._session = session

    async def save(self, proposal: Proposal) -> Proposal:
        """Persist a new proposal.

        Args:
            proposal: Filled proposal record.

        Returns:
            The record after commit with assigned fields.
        """
        self._session.add(proposal)
        await self._session.commit()
        await self._session.refresh(proposal)
        return proposal

    async def get_by_id(self, proposal_id: str) -> Proposal | None:
        """Fetch a proposal by public id.

        Args:
            proposal_id: Public proposal identifier.

        Returns:
            Proposal or None.
        """
        return await self._session.get(Proposal, proposal_id)

    async def register_view(self, proposal: Proposal) -> Proposal:
        """Increment the view counter of a proposal.

        Args:
            proposal: Fetched proposal record.

        Returns:
            The record with the updated counter.
        """
        proposal.views += 1
        self._session.add(proposal)
        await self._session.commit()
        await self._session.refresh(proposal)
        return proposal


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
