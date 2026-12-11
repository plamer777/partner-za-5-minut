"""FastAPI application factory and wiring."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import catalog, nearby, proposals
from app.core.container import Container
from app.core.settings import Settings, settings
from app.domain.exceptions import ExternalServiceError, NotFoundError
from app.infrastructure.geo.client import GeoSearchClient


def create_app(
    config: Settings | None = None,
    geo_client: GeoSearchClient | None = None,
) -> FastAPI:
    """Build the FastAPI app with its composition root.

    Args:
        config: Настройки; без аргумента — общий `settings`.
        geo_client: Подмена geo-клиента (тесты); без аргумента — OsmClient.

    Returns:
        Готовое ASGI-приложение.
    """
    resolved_config = config or settings

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        """Init the container on startup and release it on shutdown.

        Args:
            app: Экземпляр FastAPI.

        Yields:
            Управление приложению между startup и shutdown.
        """
        container = Container(resolved_config, geo_client)
        await container.init()
        app.state.container = container
        yield
        await container.aclose()

    app = FastAPI(title="Партнёр за 5 минут", lifespan=lifespan)
    _register_handlers(app)
    app.include_router(catalog.router, prefix="/api/v1")
    app.include_router(proposals.router, prefix="/api/v1")
    app.include_router(nearby.router, prefix="/api/v1")
    app.mount(
        "/",
        StaticFiles(directory=resolved_config.FRONTEND_DIR, html=True, check_dir=False),
        name="frontend",
    )
    return app


def _register_handlers(app: FastAPI) -> None:
    """Attach exception handlers and the liveness probe.

    Args:
        app: Экземпляр FastAPI.
    """

    @app.exception_handler(NotFoundError)
    def handle_not_found(request: Request, exc: NotFoundError) -> JSONResponse:
        """Map domain misses to 404.

        Args:
            request: Запрос.
            exc: Доменное исключение.

        Returns:
            JSONResponse 404.
        """
        del request
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ExternalServiceError)
    def handle_external(request: Request, exc: ExternalServiceError) -> JSONResponse:
        """Map external provider failures to 502.

        Args:
            request: Запрос.
            exc: Ошибка внешнего сервиса.

        Returns:
            JSONResponse 502.
        """
        del request
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.get("/api/health")
    def health() -> dict:
        """Liveness probe.

        Returns:
            Статус приложения.
        """
        return {"status": "ok"}


app = create_app()
