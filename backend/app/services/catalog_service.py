"""Catalog use cases: niches, partner fits, mechanics."""

from fastapi import HTTPException, status

from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
)
from app.schemas.catalog import MechanicOut, NicheOut, OfferPreset, PartnerOut


class CatalogService:
    """Serves the niche catalog and wizard recommendations."""

    def __init__(
        self,
        catalog_repo: CatalogRepository,
        colocation_repo: ColocationRepository,
    ) -> None:
        """Wire the service to the catalog and colocation repositories.

        Args:
            catalog_repo: Catalog repository of the request.
            colocation_repo: Measured adjacency of the request.
        """
        self._catalog_repo = catalog_repo
        self._colocation_repo = colocation_repo

    async def list_niches(self) -> list[NicheOut]:
        """List all niches for the wizard's first step.

        Returns:
            Niches in catalog order.
        """
        niches = await self._catalog_repo.list_niches()
        return [
            NicheOut(slug=n.slug, name=n.name, emoji=n.emoji, audience=n.audience)
            for n in niches
        ]

    async def list_partners(self, niche_slug: str) -> list[PartnerOut]:
        """List partner niches for the given niche.

        Args:
            niche_slug: Slug of the chosen niche.

        Returns:
            Partner niches by descending fit score.

        Raises:
            HTTPException: No niche with that slug.
        """
        niche = await self._catalog_repo.find_niche(niche_slug)
        if niche is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: niche {niche_slug}")

        fits = await self._catalog_repo.list_partner_fits(niche.id)
        measured = await self._colocation_repo.stats_map(niche_slug)
        pairs = [
            PartnerOut(
                slug=to.slug,
                name=to.name,
                emoji=to.emoji,
                why=fit.why,
                score=stat[0] if stat else fit.score,
                measured_pct=stat[0] if stat else None,
                measured_total=stat[1] if stat else None,
            )
            for fit, to in fits
            for stat in (measured.get(to.slug),)
        ]
        # Measured rows must keep the "best first" ordering too.
        if measured:
            pairs.sort(key=lambda p: p.score, reverse=True)
        return pairs

    async def list_mechanics(self, from_slug: str, to_slug: str) -> list[MechanicOut]:
        """List mechanics recommended for a niche pair.

        Args:
            from_slug: Slug of the source niche.
            to_slug: Slug of the partner niche.

        Returns:
            Recommended mechanics of the pair.

        Raises:
            HTTPException: Niche or pair missing from the matrix.
        """
        from_niche = await self._catalog_repo.find_niche(from_slug)
        to_niche = await self._catalog_repo.find_niche(to_slug)
        if from_niche is None or to_niche is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: niche {from_slug}/{to_slug}")

        fit = await self._catalog_repo.find_partner_fit(from_niche.id, to_niche.id)
        if fit is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"not found: fit {from_slug}→{to_slug}")

        mechanics = await self._catalog_repo.list_fit_mechanics(fit.id)
        return [
            MechanicOut(
                slug=m.slug,
                name=m.name,
                description=m.description,
                how_it_works=m.how_it_works,
                default_offer=m.default_offer,
                offer_presets=[
                    OfferPreset.model_validate(row)
                    for row in fm.offer_presets or m.offer_presets
                ],
            )
            for m, fm in mechanics
        ]
