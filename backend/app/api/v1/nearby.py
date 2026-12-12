from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_nearby_service
from app.domain.exceptions import ValidationError
from app.schemas.nearby import NearbyOut, SuggestOut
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
    *,
    address: str | None = Query(
        default=None, min_length=3, description="Address of your business"
    ),
    lat: float | None = Query(default=None, description="Picked latitude"),
    lon: float | None = Query(default=None, description="Picked longitude"),
    display: str | None = Query(
        default=None, description="Chosen suggestion label"
    ),
    niche_slug: str = Query(..., description="Partner niche slug"),
    service: NearbyService = Depends(get_nearby_service),
) -> NearbyOut:
    """Find real businesses of the partner niche near the address.

    Args:
        address: Free-form address (geocoded), or...
        lat: ...coordinates picked from the autocomplete...
        lon: ...paired with longitude...
        display: ...and the suggestion label.
        niche_slug: Partner niche slug.
        service: Nearby use case.

    Returns:
        Resolved address and found places.

    Raises:
        ValidationError: Neither an address nor a full coordinate set.
    """
    if lat is not None and lon is not None:
        return await service.find_places_at(
            lat, lon, display or "выбранная точка", niche_slug
        )
    if address:
        return await service.find_places(address, niche_slug)
    raise ValidationError("address-or-coords")
