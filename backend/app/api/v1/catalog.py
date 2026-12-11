from fastapi import APIRouter, Depends

from app.api.v1.deps import get_catalog_service
from app.schemas.catalog import MechanicOut, NicheOut, PartnerOut
from app.services.catalog_service import CatalogService

router = APIRouter(tags=["catalog"])


@router.get("/niches", response_model=list[NicheOut])
async def list_niches(
    service: CatalogService = Depends(get_catalog_service),
) -> list[NicheOut]:
    """List all niches for the wizard's first step.

    Args:
        service: Use case справочника.

    Returns:
        Список ниш.
    """
    return await service.list_niches()


@router.get("/niches/{slug}/partners", response_model=list[PartnerOut])
async def list_partners(
    slug: str,
    service: CatalogService = Depends(get_catalog_service),
) -> list[PartnerOut]:
    """List partner niches for the given niche.

    Args:
        slug: Слаг выбранной ниши.
        service: Use case справочника.

    Returns:
        Партнёрские ниши по убыванию силы связки.
    """
    return await service.list_partners(slug)


@router.get("/mechanics", response_model=list[MechanicOut])
async def list_mechanics(
    from_slug: str,
    to_slug: str,
    service: CatalogService = Depends(get_catalog_service),
) -> list[MechanicOut]:
    """List mechanics recommended for a niche pair.

    Args:
        from_slug: Слаг исходной ниши.
        to_slug: Слаг ниши-партнёра.
        service: Use case справочника.

    Returns:
        Рекомендованные механики связки.
    """
    return await service.list_mechanics(from_slug, to_slug)
