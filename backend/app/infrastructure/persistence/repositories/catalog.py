"""Repository over the curated catalog: niches, fits, mechanics."""

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.infrastructure.persistence.models import FitMechanic, Mechanic, Niche, PartnerFit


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

    async def list_all_fits(self) -> list[tuple[PartnerFit, str, str]]:
        """List every synergy pair with both niche slugs.

        Returns:
            (PartnerFit, from_slug, to_slug) triples.
        """
        to_niche = Niche.__table__.alias("to_niche")
        result = await self._session.exec(
            select(PartnerFit, Niche.slug, to_niche.c.slug)
            .join(Niche, PartnerFit.from_niche_id == Niche.id)
            .join(to_niche, PartnerFit.to_niche_id == to_niche.c.id)
        )
        return [(fit, from_slug, to_slug) for fit, from_slug, to_slug in result.all()]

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

    async def list_fit_mechanics(
        self, partner_fit_id: int
    ) -> list[tuple[Mechanic, FitMechanic]]:
        """List mechanics recommended for a niche pair.

        Args:
            partner_fit_id: Synergy record id.

        Returns:
            (Mechanic, FitMechanic) pairs in seeding order — the join row
            carries the pair-specific offer presets.
        """
        result = await self._session.exec(
            select(Mechanic, FitMechanic)
            .join(FitMechanic, FitMechanic.mechanic_id == Mechanic.id)
            .where(FitMechanic.partner_fit_id == partner_fit_id)
            .order_by(FitMechanic.id)
        )
        return list(result.all())

    async def find_fit_presets(
        self, from_niche_id: int, to_niche_id: int, mechanic_id: int
    ) -> list[dict]:
        """Offer presets of the pair's fit-mechanic slot.

        Args:
            from_niche_id: Sender niche id.
            to_niche_id: Partner niche id.
            mechanic_id: Mechanic id.

        Returns:
            Preset dicts or [] when the pair/slot is missing.
        """
        result = await self._session.exec(
            select(FitMechanic.offer_presets)
            .join(PartnerFit, FitMechanic.partner_fit_id == PartnerFit.id)
            .where(
                PartnerFit.from_niche_id == from_niche_id,
                PartnerFit.to_niche_id == to_niche_id,
                FitMechanic.mechanic_id == mechanic_id,
            )
        )
        return result.first() or []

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
