"""Request-scoped dependencies: session and built services."""

from collections.abc import AsyncGenerator

from fastapi import Depends, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.container import Container
from app.services.catalog_service import CatalogService
from app.services.nearby_service import NearbyService
from app.services.proposal_service import ProposalService


def get_container(request: Request) -> Container:
    """Return the app-level container.

    Args:
        request: Current HTTP request.

    Returns:
        Container from app.state.
    """
    return request.app.state.container


async def get_session(
    container: Container = Depends(get_container),
) -> AsyncGenerator[AsyncSession, None]:
    """Yield a request-scoped session.

    Args:
        container: Application container.

    Yields:
        Open session, closed after the request.
    """
    session = container.open_session()
    try:
        yield session
    finally:
        await session.close()


def get_catalog_service(
    session: AsyncSession = Depends(get_session),
    container: Container = Depends(get_container),
) -> CatalogService:
    """Build the catalog use case for the request.

    Args:
        session: Request session.
        container: Application container.

    Returns:
        CatalogService.
    """
    return container.catalog_service(session)


def get_proposal_service(
    session: AsyncSession = Depends(get_session),
    container: Container = Depends(get_container),
) -> ProposalService:
    """Build the proposal use case for the request.

    Args:
        session: Request session.
        container: Application container.

    Returns:
        ProposalService.
    """
    return container.proposal_service(session)


def get_nearby_service(
    session: AsyncSession = Depends(get_session),
    container: Container = Depends(get_container),
) -> NearbyService:
    """Build the nearby use case for the request.

    Args:
        session: Request session.
        container: Application container.

    Returns:
        NearbyService.
    """
    return container.nearby_service(session)
