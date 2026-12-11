"""Composition root: the single place where app objects are created."""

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
    """Owns the engine, clients and service factories."""

    def __init__(
        self,
        config: Settings | None = None,
        geo_client: GeoSearchClient | None = None,
    ) -> None:
        """Wire infrastructure; nothing expensive happens here yet.

        Args:
            config: Settings for wiring; without it the shared `settings`.
            geo_client: Geo client override; without it — OsmClient.
        """
        self._settings = config or settings
        self.engine = create_async_engine(
            self._settings.database_url,
            pool_pre_ping=self._settings.DB_POOL_PRE_PING,
        )
        self._session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
        self.geo_client: GeoSearchClient = geo_client or OsmClient(self._settings)
        self.pitch_renderer = PitchRenderer()

    def open_session(self) -> AsyncSession:
        """Open a new session for a request or background operation.

        Returns:
            New async session (async context manager).
        """
        return self._session_factory()

    def catalog_service(self, session: AsyncSession) -> CatalogService:
        """Build CatalogService for the session.

        Args:
            session: Open request session.

        Returns:
            Ready catalog use case.
        """
        return CatalogService(CatalogRepository(session))

    def proposal_service(self, session: AsyncSession) -> ProposalService:
        """Build ProposalService for the session.

        Args:
            session: Open request session.

        Returns:
            Ready proposal use case.
        """
        return ProposalService(
            CatalogRepository(session),
            ProposalRepository(session),
            self.pitch_renderer,
        )

    def nearby_service(self, session: AsyncSession) -> NearbyService:
        """Build NearbyService for the session.

        Args:
            session: Open request session.

        Returns:
            Ready nearby use case.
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
            session: Open session.

        Returns:
            Ready catalog seeder.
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
