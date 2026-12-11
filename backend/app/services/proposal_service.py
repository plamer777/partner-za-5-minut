"""Use case: генерация и выдача предложений о партнёрстве."""

from app.domain.exceptions import NotFoundError
from app.infrastructure.persistence.models import Mechanic, Niche, Proposal
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ProposalRepository,
)
from app.schemas.proposals import ProposalCreate, ProposalOut
from app.services.pitch import PitchRenderer


class ProposalService:
    """Собирает предложение: связка + механика + питч + публичная ссылка."""

    def __init__(
        self,
        catalog_repo: CatalogRepository,
        proposal_repo: ProposalRepository,
        pitch_renderer: PitchRenderer,
    ) -> None:
        """Wire repositories and the pitch renderer.

        Args:
            catalog_repo: Репозиторий справочника.
            proposal_repo: Репозиторий предложений.
            pitch_renderer: Рендерер текста питча.
        """
        self._catalog_repo = catalog_repo
        self._proposal_repo = proposal_repo
        self._pitch_renderer = pitch_renderer

    async def create(self, body: ProposalCreate) -> ProposalOut:
        """Create a proposal and return its public card.

        Args:
            body: Вводы мастера (слаги, оффер, адресат).

        Returns:
            Карточка предложения с share-ссылкой.

        Raises:
            NotFoundError: Неизвестный slug ниши/механики или пара не в матрице.
        """
        from_niche, to_niche, mechanic, template = await self._resolve_inputs(body)

        pitch_text = self._pitch_renderer.render(
            template,
            from_niche=from_niche,
            to_niche=to_niche,
            mechanic=mechanic,
            to_business_name=body.to_business_name,
            author_name=body.author_name,
            offer_text=body.offer_text,
        )

        proposal = await self._proposal_repo.save(
            Proposal(
                from_niche_id=from_niche.id,
                to_niche_id=to_niche.id,
                mechanic_id=mechanic.id,
                to_business_name=body.to_business_name,
                to_business_address=body.to_business_address,
                author_name=body.author_name,
                offer_text=body.offer_text,
                pitch_text=pitch_text,
            )
        )
        return self._to_out(proposal, from_niche, to_niche, mechanic)

    async def get_and_register_view(self, proposal_id: str) -> ProposalOut:
        """Fetch a proposal card and count the view.

        Args:
            proposal_id: Публичный идентификатор предложения.

        Returns:
            Карточка предложения.

        Raises:
            NotFoundError: Предложение с таким id не существует.
        """
        proposal = await self._proposal_repo.get_by_id(proposal_id)
        if proposal is None:
            raise NotFoundError(f"proposal '{proposal_id}'")

        from_niche = await self._catalog_repo.get_niche(proposal.from_niche_id)
        to_niche = await self._catalog_repo.get_niche(proposal.to_niche_id)
        mechanic = await self._catalog_repo.get_mechanic(proposal.mechanic_id)
        if from_niche is None or to_niche is None or mechanic is None:
            raise NotFoundError(f"proposal '{proposal_id}' references")

        proposal = await self._proposal_repo.register_view(proposal)
        return self._to_out(proposal, from_niche, to_niche, mechanic)

    async def _resolve_inputs(
        self, body: ProposalCreate
    ) -> tuple[Niche, Niche, Mechanic, str]:
        """Validate slugs and pick the pitch template for the pair+mechanic.

        Args:
            body: Вводы мастера.

        Returns:
            (from_niche, to_niche, mechanic, pitch_template).

        Raises:
            NotFoundError: Любой slug неизвестен или механика не рекомендована паре.
        """
        from_niche = await self._catalog_repo.find_niche(body.from_slug)
        to_niche = await self._catalog_repo.find_niche(body.to_slug)
        mechanic = await self._catalog_repo.find_mechanic(body.mechanic_slug)
        if from_niche is None or to_niche is None or mechanic is None:
            raise NotFoundError("niche or mechanic slug")

        fit = await self._catalog_repo.find_partner_fit(from_niche.id, to_niche.id)
        if fit is None:
            raise NotFoundError(f"fit '{body.from_slug}'→'{body.to_slug}'")

        fit_mechanic = await self._catalog_repo.find_fit_mechanic(fit.id, mechanic.id)
        template = fit_mechanic.pitch_template if fit_mechanic else ""
        return from_niche, to_niche, mechanic, template

    @staticmethod
    def _to_out(
        proposal: Proposal,
        from_niche: Niche,
        to_niche: Niche,
        mechanic: Mechanic,
    ) -> ProposalOut:
        """Map the record to its public card.

        Args:
            proposal: Запись предложения.
            from_niche: Ниша автора.
            to_niche: Ниша партнёра.
            mechanic: Механика.

        Returns:
            ProposalOut для API-ответа.
        """
        return ProposalOut(
            id=proposal.id,
            share_path=f"/#/p/{proposal.id}",
            from_niche=from_niche.name,
            to_niche=to_niche.name,
            mechanic_name=mechanic.name,
            to_business_name=proposal.to_business_name,
            to_business_address=proposal.to_business_address,
            author_name=proposal.author_name,
            offer_text=proposal.offer_text,
            pitch_text=proposal.pitch_text,
            views=proposal.views,
            created_at=proposal.created_at,
        )
