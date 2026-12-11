from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_nearby_service
from app.schemas.nearby import NearbyOut
from app.services.nearby_service import NearbyService

router = APIRouter(tags=["nearby"])


@router.get("/nearby", response_model=NearbyOut)
async def find_nearby(
    address: str = Query(..., min_length=3, description="Адрес вашего бизнеса"),
    niche_slug: str = Query(..., description="Слаг ниши партнёра"),
    service: NearbyService = Depends(get_nearby_service),
) -> NearbyOut:
    """Find real businesses of the partner niche near the address.

    Args:
        address: Адрес бизнеса пользователя.
        niche_slug: Слаг ниши-партнёра.
        service: Use case поиска рядом.

    Returns:
        Разрешённый адрес и найденные места.
    """
    return await service.find_places(address, niche_slug)
