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
        body: Wizard inputs.
        service: Proposal use case.

    Returns:
        Proposal card with the share link.
    """
    return await service.create(body)


@router.get("/proposals/{proposal_id}", response_model=ProposalOut)
async def get_proposal(
    proposal_id: str,
    service: ProposalService = Depends(get_proposal_service),
) -> ProposalOut:
    """Fetch a proposal card and count the view.

    Args:
        proposal_id: Public identifier.
        service: Proposal use case.

    Returns:
        Proposal card.
    """
    return await service.get_and_register_view(proposal_id)
