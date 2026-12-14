"""Composition root: the single place where app objects are created."""

import logging

import redis.asyncio as redis
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.log_filters import install_secret_redaction
from app.core.settings import Settings, settings
from app.infrastructure.cache import GeoCacheStore, RedisGeoCache
from app.infrastructure.geo.chain_client import GeoClientChain
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.geo.geoapify_client import GeoapifyClient
from app.infrastructure.geo.osm_client import OsmClient
from app.infrastructure.persistence.factory import PersistenceFactory
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    ColocationRepository,
    PoiRepository,
    ProposalRepository,
    TrackingRepository,
)
from app.infrastructure.persistence.repositories.proposal_repos import (
    ProposalRepos,
)
from app.infrastructure.persistence.seeding import CatalogSeeder
from app.infrastructure.persistence.stats_seeding import StatsSeeder
from app.infrastructure.storage.client import ObjectStorage
from app.infrastructure.storage.minio_storage import MinioStorage
from app.infrastructure.telegram.sender import TelegramSender
from app.services.catalog_service import CatalogService
from app.services.colocation_service import ColocationService
from app.services.nearby_service import NearbyService
from app.services.notifying.proposal_notifier import ProposalNotifier
from app.services.proposal_service import ProposalService
from app.services.rendering.coupon import CouponRenderer
from app.services.rendering.invitation import InvitationRenderer
from app.services.rendering.logo import LogoNormalizer
from app.services.rendering.pitch import PitchRenderer
from app.services.rendering.qr import QrRenderer
from app.services.rendering.renderers import ProposalRenderers
from app.services.resolvers.link_resolver import LinkResolver

logger = logging.getLogger(__name__)


class Container:
    """Owns the engine, clients and service factories."""

    def __init__(
        self,
        config: Settings | None = None,
        geo_client: GeoSearchClient | None = None,
        storage: ObjectStorage | None = None,
        cache: GeoCacheStore | None = None,
    ) -> None:
        """Wire infrastructure; nothing expensive happens here yet.

        Args:
            config: Settings for wiring; without it the shared `settings`.
            geo_client: Geo client override; without it — OsmClient.
            storage: Object storage override; without it — MinioStorage.
            cache: Response cache override; without it — RedisGeoCache
                on the shared broker connection.
        """
        self.settings = config or settings
        install_secret_redaction()
        self._persistence = PersistenceFactory(self.settings)
        self.geo_client: GeoSearchClient = geo_client or self._build_geo_chain()
        self.storage: ObjectStorage = storage or MinioStorage(self.settings)
        if cache is not None:
            self.cache: GeoCacheStore = cache
        else:
            self.cache = RedisGeoCache(
                self.settings,
                redis.Redis.from_url(
                    self.settings.REDIS_URL, decode_responses=True
                ),
            )
        self.renderers = ProposalRenderers(
            pitch=PitchRenderer(),
            coupon=CouponRenderer(self.settings, QrRenderer()),
            invitation=InvitationRenderer(self.settings, QrRenderer()),
            logo=LogoNormalizer(),
            links=LinkResolver(
                self.settings.PUBLIC_BASE_URL,
                self.settings.TELEGRAM_BOT_USERNAME,
            ),
        )
        self.telegram_sender = TelegramSender(self.settings)

    def _build_geo_chain(self) -> GeoSearchClient:
        """Assemble the geo provider chain, most-reliable first.

        With a Geoapify key configured the commercial provider answers
        first (fast, stable); the free OSM endpoints stay as the backup —
        and as the only provider without a key.

        Returns:
            Single client or a chain, depending on what's configured.
        """
        clients: list[GeoSearchClient] = []
        if self.settings.GEOAPIFY_API_KEY:
            clients.append(GeoapifyClient(self.settings))
        clients.append(OsmClient(self.settings))
        if len(clients) == 1:
            return clients[0]
        return GeoClientChain(clients)

    def open_session(self) -> AsyncSession:
        """Open a new session for a request or background operation.

        Returns:
            New async session (async context manager).
        """
        return self._persistence.sessions()

    def catalog_service(self, session: AsyncSession) -> CatalogService:
        """Build CatalogService for the session.

        Args:
            session: Open request session.

        Returns:
            Ready catalog use case.
        """
        return CatalogService(
            CatalogRepository(session), ColocationRepository(session)
        )

    def proposal_service(self, session: AsyncSession) -> ProposalService:
        """Build ProposalService for the session.

        Args:
            session: Open request session.

        Returns:
            Ready proposal use case.
        """
        return ProposalService(
            config=self.settings,
            repos=ProposalRepos(
                CatalogRepository(session), ProposalRepository(session)
            ),
            renderers=self.renderers,
            storage=self.storage,
            notifier=ProposalNotifier(
                TrackingRepository(session), self.telegram_sender
            ),
        )

    def nearby_service(self, session: AsyncSession) -> NearbyService:
        """Build NearbyService for the session.

        Args:
            session: Open request session.

        Returns:
            Ready nearby use case.
        """
        return NearbyService(
            self.settings,
            self.geo_client,
            CatalogRepository(session),
            self.cache,
            PoiRepository(session),
        )

    def colocation_service(self, session: AsyncSession) -> ColocationService:
        """Build ColocationService for the session (nightly job entry).

        Args:
            session: Open session.

        Returns:
            Ready collection service over the geo provider chain.
        """
        return ColocationService(
            config=self.settings,
            catalog_repo=CatalogRepository(session),
            colocation_repo=ColocationRepository(session),
            poi_repo=PoiRepository(session),
            geo_client=self.geo_client,
        )

    def catalog_seeder(self, session: AsyncSession) -> CatalogSeeder:
        """Build the catalog seeder for the session.

        Args:
            session: Open session.

        Returns:
            Ready catalog seeder.
        """
        return CatalogSeeder(session)

    def stats_seeder(self, session: AsyncSession) -> StatsSeeder:
        """Build the co-location stats seeder for the session.

        Args:
            session: Open session.

        Returns:
            Ready stats seeder.
        """
        return StatsSeeder(session)

    async def seed(self) -> None:
        """Seed initial data: catalog + measured co-location stats."""
        async with self.open_session() as session:
            await self.catalog_seeder(session).seed_if_empty()
            await self.stats_seeder(session).seed_if_empty()

    async def init(self) -> None:
        """Seed initial data, ensure the bucket, probe the bot token.

        A missing or rejected token disables bot links instead of
        advertising a dead bot on every proposal card.
        """
        await self.storage.ensure_bucket()
        await self.seed()
        if not await self.telegram_sender.verify():
            self.renderers.links.disable_bot()
            logger.warning("telegram bot unavailable — bot links disabled")

    async def aclose(self) -> None:
        """Release external clients and the engine."""
        await self.geo_client.aclose()
        await self.storage.aclose()
        await self.cache.aclose()
        await self.telegram_sender.aclose()
        await self._persistence.close()
