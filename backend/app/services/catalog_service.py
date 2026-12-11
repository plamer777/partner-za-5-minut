"""Catalog use cases: niches, partner fits, mechanics."""

from app.domain.exceptions import NotFoundError
from app.infrastructure.persistence.repositories import CatalogRepository
from app.schemas.catalog import MechanicOut, NicheOut, PartnerOut


class CatalogService:
    """Serves the niche catalog and wizard recommendations."""

    def __init__(self, catalog_repo: CatalogRepository) -> None:
        """Wire the service to the catalog repository.

        Args:
            catalog_repo: Catalog repository of the request.
        """
        self._catalog_repo = catalog_repo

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
            NotFoundError: No niche with that slug.
        """
        niche = await self._catalog_repo.find_niche(niche_slug)
        if niche is None:
            raise NotFoundError("niche", niche_slug)

        fits = await self._catalog_repo.list_partner_fits(niche.id)
        return [
            PartnerOut(
                slug=to.slug,
                name=to.name,
                emoji=to.emoji,
                why=fit.why,
                score=fit.score,
            )
            for fit, to in fits
        ]

    async def list_mechanics(self, from_slug: str, to_slug: str) -> list[MechanicOut]:
        """List mechanics recommended for a niche pair.

        Args:
            from_slug: Slug of the source niche.
            to_slug: Slug of the partner niche.

        Returns:
            Recommended mechanics of the pair.

        Raises:
            NotFoundError: Niche or pair missing from the matrix.
        """
        from_niche = await self._catalog_repo.find_niche(from_slug)
        to_niche = await self._catalog_repo.find_niche(to_slug)
        if from_niche is None or to_niche is None:
            raise NotFoundError("niche", f"{from_slug}/{to_slug}")

        fit = await self._catalog_repo.find_partner_fit(from_niche.id, to_niche.id)
        if fit is None:
            raise NotFoundError("fit", f"{from_slug}→{to_slug}")

        mechanics = await self._catalog_repo.list_fit_mechanics(fit.id)
        return [
            MechanicOut(
                slug=m.slug,
                name=m.name,
                description=m.description,
                how_it_works=m.how_it_works,
                default_offer=m.default_offer,
            )
            for m in mechanics
        ]
