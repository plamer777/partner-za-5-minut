"""Compose `seed` service entrypoint: fill the database's initial data.

Runs catalog + measured-stats seeders (both idempotent) after migrations,
then exits — the same path `Container.init()` takes at app startup, so
compose and PaaS deploys land on identical seeded state.
"""

import asyncio
import logging

from app.core.container import Container

logger = logging.getLogger(__name__)


async def main() -> None:
    """Seed initial data and release the container."""
    container = Container()
    try:
        await container.seed()
        logger.info("initial data seeded")
    finally:
        await container.aclose()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(main())
