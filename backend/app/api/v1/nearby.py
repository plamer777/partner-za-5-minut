from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.v1.deps import get_nearby_service
from app.schemas.nearby import NearbyOut, NearbyQuery, SuggestOut
from app.services.nearby_service import NearbyService

router = APIRouter(tags=["nearby"])


@router.get("/nearby/suggest", response_model=SuggestOut)
async def suggest_addresses(
    q: str = Query(..., min_length=3, description="Partial address"),
    service: NearbyService = Depends(get_nearby_service),
) -> SuggestOut:
    """Autocomplete address candidates while the user types.

    Args:
        q: Partial address.
        service: Nearby use case.

    Returns:
        Ordered candidates with coordinates.
    """
    return await service.suggest_addresses(q)


@router.get("/nearby", response_model=NearbyOut)
async def find_nearby(
    params: Annotated[NearbyQuery, Query()],
    service: NearbyService = Depends(get_nearby_service),
) -> NearbyOut:
    """Find real businesses of the partner niche near the address.

    Args:
        params: Either a free-form address (geocoded) or the picked
            coordinates + suggestion label, plus the partner niche slug.
        service: Nearby use case.

    Returns:
        Resolved address and found places.

    Raises:
        HTTPException: Neither an address nor a full coordinate set.
    """
    if params.lat is not None and params.lon is not None:
        return await service.find_places_at(
            params.lat, params.lon, params.display or "выбранная точка", params.niche_slug
        )
    if params.address:
        return await service.find_places(params.address, params.niche_slug)
    raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid: address-or-coords")
