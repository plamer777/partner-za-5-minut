"""Composition root: единая точка инициализации объектов приложения."""

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.settings import Settings, settings
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.geo.osm_client import OsmClient
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    GeoCacheRepository,
    ProposalRepository,
)
from app.infrastructure.persistence.seeding import CatalogSeeder
from app.services.catalog_service import CatalogService
from app.services.nearby_service import NearbyService
from app.services.pitch import PitchRenderer
from app.services.proposal_service import ProposalService


class Container:
    """Владеет engine, клиентами и фабриками сервисов."""

    def __init__(
        self,
        config: Settings | None = None,
        geo_client: GeoSearchClient | None = None,
    ) -> None:
        """Wire infrastructure; nothing expensive happens here yet.

        Args:
            config: Settings для wiring; без аргумента — общий `settings`.
            geo_client: Подмена geo-клиента; без аргумента — OsmClient.
        """
        self._settings = config or settings
        self.engine = create_async_engine(
            self._settings.database_url, pool_pre_ping=True
        )
        self._session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
        self.geo_client: GeoSearchClient = geo_client or OsmClient(self._settings)
        self.pitch_renderer = PitchRenderer()

    def open_session(self) -> AsyncSession:
        """Open a new session for a request or background operation.

        Returns:
            Новая async-сессия (async context manager).
        """
        return self._session_factory()

    def catalog_service(self, session: AsyncSession) -> CatalogService:
        """Build CatalogService for the session.

        Args:
            session: Открытая сессия запроса.

        Returns:
            Готовый use case справочника.
        """
        return CatalogService(CatalogRepository(session))

    def proposal_service(self, session: AsyncSession) -> ProposalService:
        """Build ProposalService for the session.

        Args:
            session: Открытая сессия запроса.

        Returns:
            Готовый use case предложений.
        """
        return ProposalService(
            CatalogRepository(session),
            ProposalRepository(session),
            self.pitch_renderer,
        )

    def nearby_service(self, session: AsyncSession) -> NearbyService:
        """Build NearbyService for the session.

        Args:
            session: Открытая сессия запроса.

        Returns:
            Готовый use case поиска рядом.
        """
        return NearbyService(
            self._settings,
            self.geo_client,
            CatalogRepository(session),
            GeoCacheRepository(session),
        )

    def catalog_seeder(self, session: AsyncSession) -> CatalogSeeder:
        """Build the catalog seeder for the session.

        Args:
            session: Открытая сессия.

        Returns:
            Готовый сидер справочника.
        """
        return CatalogSeeder(session)

    async def init(self) -> None:
        """Seed the catalog; migrations run separately via alembic."""
        async with self.open_session() as session:
            await self.catalog_seeder(session).seed_if_empty()

    async def aclose(self) -> None:
        """Release external clients and the engine."""
        await self.geo_client.aclose()
        await self.engine.dispose()
