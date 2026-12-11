"""Scheduled task: refresh measured niche co-location when stale."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.settings import settings
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
    PoiRepository,
)
from app.services.colocation_service import ColocationService
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="partner_finder.refresh_colocations")
def refresh_colocations() -> dict:
    """Refresh co-location measurements when absent or stale.

    Returns:
        {"status": "skipped"|"refreshed", "written": int}.
    """
    return asyncio.run(_run())


async def _run() -> dict:
    """Execute the guarded refresh on a worker-owned session.

    Returns:
        Task result dict for the backend/log.
    """
    engine = create_async_engine(settings.database_url)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    try:
        async with session_factory() as session:
            service = ColocationService(
                config=settings,
                catalog_repo=CatalogRepository(session),
                colocation_repo=ColocationRepository(session),
                poi_repo=PoiRepository(session),
            )
            if not await service.is_stale():
                return {"status": "skipped", "written": 0}

            written = await service.refresh()
            return {"status": "refreshed", "written": written}
    finally:
        await engine.dispose()
