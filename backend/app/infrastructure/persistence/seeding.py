"""Load the knowledge base from catalog.json into an empty database.

Content lives in JSON (data, not code): niches, the synergy matrix,
mechanics and pitch templates. The seeder is idempotent — with a
non-empty niches table it exits without writing.
"""

import json
from pathlib import Path

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.infrastructure.persistence.models import (
    FitMechanic,
    Mechanic,
    Niche,
    PartnerFit,
)

CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"


class CatalogSeeder:
    """Fills the catalog from catalog.json on first start."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the seeder to a session.

        Args:
            session: Open async session.
        """
        self._session = session

    async def seed_if_empty(self) -> None:
        """Insert catalog rows when the niches table is empty."""
        result = await self._session.exec(select(Niche))
        if result.first() is not None:
            return

        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

        niche_by_slug = await self._insert_niches(catalog["niches"])
        mechanic_by_slug, template_by_slug = await self._insert_mechanics(
            catalog["mechanics"]
        )
        await self._insert_fits(
            catalog["fits"], niche_by_slug, mechanic_by_slug, template_by_slug
        )
        await self._session.commit()

    async def _insert_niches(self, niches: list[dict]) -> dict[str, Niche]:
        """Insert niche rows.

        Args:
            niches: Raw niche entries from JSON.

        Returns:
            Mapping slug -> created Niche.
        """
        niche_by_slug: dict[str, Niche] = {}
        for row in niches:
            niche = Niche(
                slug=row["slug"],
                name=row["name"],
                emoji=row["emoji"],
                audience=row["audience"],
            )
            self._session.add(niche)
            niche_by_slug[niche.slug] = niche
        await self._session.flush()
        return niche_by_slug

    async def _insert_mechanics(
        self, mechanics: list[dict]
    ) -> tuple[dict[str, Mechanic], dict[str, str]]:
        """Insert mechanic rows.

        Args:
            mechanics: Raw mechanic entries from JSON.

        Returns:
            (slug -> Mechanic, slug -> pitch_template).
        """
        mechanic_by_slug: dict[str, Mechanic] = {}
        template_by_slug: dict[str, str] = {}
        for row in mechanics:
            mechanic = Mechanic(
                slug=row["slug"],
                name=row["name"],
                description=row["description"],
                how_it_works=row["how_it_works"],
                default_offer=row["default_offer"],
                offer_presets=row.get("offer_presets", []),
            )
            self._session.add(mechanic)
            mechanic_by_slug[mechanic.slug] = mechanic
            template_by_slug[mechanic.slug] = row["pitch_template"]
        await self._session.flush()
        return mechanic_by_slug, template_by_slug

    async def _insert_fits(
        self,
        fits: list[dict],
        niche_by_slug: dict[str, Niche],
        mechanic_by_slug: dict[str, Mechanic],
        template_by_slug: dict[str, str],
    ) -> None:
        """Insert partner-fit rows with their recommended mechanics.

        Args:
            fits: Raw fit entries from JSON.
            niche_by_slug: slug -> Niche.
            mechanic_by_slug: slug -> Mechanic.
            template_by_slug: mechanic slug -> pitch template.
        """
        for row in fits:
            fit = PartnerFit(
                from_niche_id=niche_by_slug[row["from"]].id,
                to_niche_id=niche_by_slug[row["to"]].id,
                why=row["why"],
                score=row["score"],
            )
            self._session.add(fit)
            await self._session.flush()

            for slot in row["mechanics"]:
                mechanic_slug = slot["slug"]
                mechanic = mechanic_by_slug[mechanic_slug]
                self._session.add(
                    FitMechanic(
                        partner_fit_id=fit.id,
                        mechanic_id=mechanic.id,
                        pitch_template=template_by_slug[mechanic_slug],
                        offer_presets=slot.get("presets") or mechanic.offer_presets,
                    )
                )
