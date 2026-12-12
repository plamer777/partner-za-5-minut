"""Scheduled task: refresh measured niche co-location when stale."""

import asyncio
import logging

from app.core.container import Container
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
    """Execute the guarded refresh on a worker-owned container.

    The container wires the same geo chain the API uses: Geoapify
    first when the key is set, OSM mirrors behind it.

    Returns:
        Task result dict for the backend/log.
    """
    container = Container()
    try:
        async with container.open_session() as session:
            service = container.colocation_service(session)
            if not await service.is_stale():
                return {"status": "skipped", "written": 0}

            written = await service.refresh()
            return {"status": "refreshed", "written": written}
    finally:
        await container.aclose()
