from fastapi import APIRouter, Depends

from app.api.v1.deps import get_proposal_service
from app.schemas.proposals import ProposalCreate, ProposalOut
from app.services.proposal_service import ProposalService

router = APIRouter(tags=["proposals"])


@router.post("/proposals", response_model=ProposalOut, status_code=201)
async def create_proposal(
    body: ProposalCreate,
    service: ProposalService = Depends(get_proposal_service),
) -> ProposalOut:
    """Create a proposal and return its public card.

    Args:
        body: Вводы мастера.
        service: Use case предложений.

    Returns:
        Карточка предложения с share-ссылкой.
    """
    return await service.create(body)


@router.get("/proposals/{proposal_id}", response_model=ProposalOut)
async def get_proposal(
    proposal_id: str,
    service: ProposalService = Depends(get_proposal_service),
) -> ProposalOut:
    """Fetch a proposal card and count the view.

    Args:
        proposal_id: Публичный идентификатор.
        service: Use case предложений.

    Returns:
        Карточка предложения.
    """
    return await service.get_and_register_view(proposal_id)
