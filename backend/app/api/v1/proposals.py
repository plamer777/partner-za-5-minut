from fastapi import APIRouter, Depends, Request, UploadFile
from fastapi.responses import Response

from app.api.v1.deps import get_container, get_proposal_service
from app.core.container import Container
from app.schemas.proposals import (
    PitchPreview,
    ProposalCreate,
    ProposalDesign,
    ProposalOut,
    ProposalRespond,
)
from app.services.proposal_service import ProposalService

router = APIRouter(tags=["proposals"])


def _external_base(request: Request, container: Container) -> str:
    """Resolve the public origin baked into QR/share links.

    Deployments expose the app under PUBLIC_BASE_URL; without it the
    request's own base URL is the best available guess.

    Args:
        request: Current HTTP request.
        container: Application container (settings source).

    Returns:
        Absolute base URL string.
    """
    return container.settings.PUBLIC_BASE_URL or str(request.base_url)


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


@router.post("/proposals/preview-pitch", response_model=PitchPreview)
async def preview_pitch(
    body: ProposalCreate,
    service: ProposalService = Depends(get_proposal_service),
) -> PitchPreview:
    """Render the pitch letter for the wizard's live preview — no record.

    Args:
        body: Wizard inputs (same shape as creation).
        service: Proposal use case.

    Returns:
        Rendered pitch text.
    """
    return PitchPreview(pitch_text=await service.preview_pitch(body))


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


@router.patch("/proposals/{proposal_id}", response_model=ProposalOut)
async def update_design(
    proposal_id: str,
    body: ProposalDesign,
    service: ProposalService = Depends(get_proposal_service),
) -> ProposalOut:
    """Update the card's palette/font/frame — creator key required.

    Args:
        proposal_id: Public identifier.
        body: New design ids plus the creator's manage key.
        service: Proposal use case.

    Returns:
        Updated proposal card.
    """
    return await service.update_design(proposal_id, body)


@router.post("/proposals/{proposal_id}/respond", response_model=ProposalOut)
async def respond_proposal(
    proposal_id: str,
    body: ProposalRespond,
    service: ProposalService = Depends(get_proposal_service),
) -> ProposalOut:
    """Record the partner's accept/decline — first response wins.

    Args:
        proposal_id: Public identifier.
        body: Chosen action.
        service: Proposal use case.

    Returns:
        Updated proposal card.
    """
    return await service.respond(proposal_id, body.action, body.creator_key)


@router.post("/proposals/{proposal_id}/logo", status_code=204)
async def upload_logo(
    proposal_id: str,
    file: UploadFile,
    service: ProposalService = Depends(get_proposal_service),
) -> None:
    """Attach a logo: validated, normalized to PNG and stored in MinIO.

    Args:
        proposal_id: Public identifier.
        file: Multipart image upload (png/jpeg/webp, ≤2 MB).
        service: Proposal use case.
    """
    data = await file.read()
    await service.attach_logo(proposal_id, data, file.content_type or "")


@router.get("/proposals/{proposal_id}/logo")
async def get_logo(
    proposal_id: str,
    service: ProposalService = Depends(get_proposal_service),
) -> Response:
    """Stream the attached logo.

    Args:
        proposal_id: Public identifier.
        service: Proposal use case.

    Returns:
        Image bytes with a long-lived cache header.
    """
    data, content_type = await service.get_logo(proposal_id)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/proposals/{proposal_id}/qr.png")
async def get_qr(
    proposal_id: str,
    request: Request,
    service: ProposalService = Depends(get_proposal_service),
    container: Container = Depends(get_container),
) -> Response:
    """QR code pointing at the public share link.

    Args:
        proposal_id: Public identifier.
        request: Request (for the external base URL).
        service: Proposal use case.

    Returns:
        PNG image.
    """
    png = await service.qr_image(proposal_id, _external_base(request, container))
    return Response(content=png, media_type="image/png")


@router.get("/proposals/{proposal_id}/download")
async def download_coupon(
    proposal_id: str,
    inline: bool = False,
    service: ProposalService = Depends(get_proposal_service),
) -> Response:
    """A5 coupon PDF for the proposal (for partner counters).

    Args:
        proposal_id: Public identifier.
        inline: Serve inline for in-page preview instead of attachment.
        service: Proposal use case.

    Returns:
        PDF document.
    """
    pdf = await service.coupon_pdf(proposal_id)
    disposition = "inline" if inline else "attachment"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="coupon-{proposal_id}.pdf"'
        },
    )


@router.get("/proposals/{proposal_id}/invitation")
async def download_invitation(
    proposal_id: str,
    request: Request,
    inline: bool = False,
    service: ProposalService = Depends(get_proposal_service),
    container: Container = Depends(get_container),
) -> Response:
    """Invitation letter PDF for the partner (B2B artifact).

    Args:
        proposal_id: Public identifier.
        request: Request (for the external base URL in the QR).
        inline: Serve inline for in-page preview instead of attachment.
        service: Proposal use case.

    Returns:
        PDF document.
    """
    pdf = await service.invitation_pdf(
        proposal_id, _external_base(request, container)
    )
    disposition = "inline" if inline else "attachment"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="invitation-{proposal_id}.pdf"'
        },
    )
