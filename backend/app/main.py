"""FastAPI application factory and wiring."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1 import catalog, nearby, proposals
from app.core.container import Container
from app.core.settings import Settings, settings
from app.core.static_files import NoCacheStaticFiles
from app.domain.exceptions import DomainError
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.storage.client import ObjectStorage


def create_app(
    config: Settings | None = None,
    geo_client: GeoSearchClient | None = None,
    storage: ObjectStorage | None = None,
) -> FastAPI:
    """Build the FastAPI app with its composition root.

    Args:
        config: Settings; without it — the shared `settings`.
        geo_client: Geo client override (tests); without it — OsmClient.
        storage: Object storage override (tests); without it — MinIO.

    Returns:
        Ready ASGI application.
    """
    resolved_config = config or settings

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        """Init the container on startup and release it on shutdown.

        Args:
            app: FastAPI instance.

        Yields:
            Control to the app between startup and shutdown.
        """
        container = Container(resolved_config, geo_client, storage)
        await container.init()
        app.state.container = container
        try:
            yield
        finally:
            await container.aclose()

    app = FastAPI(title="Партнёр за 5 минут", lifespan=lifespan)
    _register_handlers(app)
    app.include_router(catalog.router, prefix="/api/v1")
    app.include_router(proposals.router, prefix="/api/v1")
    app.include_router(nearby.router, prefix="/api/v1")
    app.mount(
        "/",
        NoCacheStaticFiles(
            directory=resolved_config.FRONTEND_DIR, html=True, check_dir=False
        ),
        name="frontend",
    )
    return app


def _register_handlers(app: FastAPI) -> None:
    """Attach the domain/catch-all handlers and the liveness probe.

    Args:
        app: FastAPI instance.
    """

    @app.exception_handler(DomainError)
    def handle_domain(request: Request, exc: DomainError) -> JSONResponse:
        """Render a domain error with its declared status and detail.

        Args:
            request: Request.
            exc: Domain error carrying status_code and detail.

        Returns:
            JSONResponse with the error's HTTP mapping.
        """
        del request
        return JSONResponse(
            status_code=exc.status_code, content={"detail": exc.detail}
        )

    @app.exception_handler(Exception)
    def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        """Return a safe 500 for errors outside the domain contract.

        Args:
            request: Request.
            exc: Unexpected exception.

        Returns:
            JSONResponse 500 without internal details.
        """
        del request
        logging.getLogger(__name__).error("unhandled error", exc_info=exc)
        return JSONResponse(
            status_code=500, content={"detail": "internal error"}
        )

    @app.get("/api/health")
    def health() -> dict:
        """Liveness probe.

        Returns:
            App status.
        """
        return {"status": "ok"}


app = create_app()
