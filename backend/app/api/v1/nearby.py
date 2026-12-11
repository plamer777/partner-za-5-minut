from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_nearby_service
from app.schemas.nearby import NearbyOut
from app.services.nearby_service import NearbyService

router = APIRouter(tags=["nearby"])


@router.get("/nearby", response_model=NearbyOut)
async def find_nearby(
    address: str = Query(..., min_length=3, description="Address of your business"),
    niche_slug: str = Query(..., description="Partner niche slug"),
    service: NearbyService = Depends(get_nearby_service),
) -> NearbyOut:
    """Find real businesses of the partner niche near the address.

    Args:
        address: User's business address.
        niche_slug: Partner niche slug.
        service: Nearby use case.

    Returns:
        Resolved address and found places.
    """
    return await service.find_places(address, niche_slug)
