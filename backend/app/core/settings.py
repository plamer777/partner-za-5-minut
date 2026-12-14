"""Application settings and constants loaded from the environment.

Fields are UPPER_CASE constants; the module-level `settings` instance is the
single importable source of configuration — import it where needed.
"""

import re
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
APP_DIR = Path(__file__).resolve().parents[1]

# Partner niche slug -> OSM tags used by the nearby search.
# External-integration lookup only; domain content lives in catalog.json.
# OSM tag aliases carrying each public contact channel, priority order —
# used to surface real partner contacts on found businesses.
OSM_CONTACT_TAGS: dict[str, tuple[str, ...]] = {
    "phone": ("phone", "contact:phone"),
    "website": ("website", "contact:website"),
    "email": ("email", "contact:email"),
    "telegram": ("contact:telegram",),
    "instagram": ("contact:instagram",),
}

NICHE_OSM_TAGS: dict[str, list[tuple[str, str]]] = {
    "coffee": [("amenity", "cafe")],
    "cafe": [("amenity", "restaurant"), ("amenity", "cafe")],
    "flowers": [("shop", "florist")],
    "photo": [("shop", "photo"), ("craft", "photographer")],
    "fitness": [("leisure", "fitness_centre")],
    "yoga": [("sport", "yoga"), ("leisure", "fitness_centre")],
    "salon": [("shop", "hairdresser"), ("shop", "beauty")],
    "barbershop": [("shop", "hairdresser")],
    "spa": [("shop", "massage"), ("leisure", "spa")],
    "cosmetology": [("shop", "beauty")],
    "dental": [("amenity", "dentist")],
    "kids": [("amenity", "kindergarten"), ("shop", "toys")],
    "clothes": [("shop", "clothes")],
    "pet": [("shop", "pet"), ("amenity", "veterinary")],
    "auto": [("amenity", "car_wash"), ("shop", "car_repair")],
    "furniture": [("shop", "furniture")],
    "repair": [("craft", "builder"), ("shop", "paint")],
}

# Partner niche slug -> Geoapify Places API categories.
# Approximations: no dedicated hairdresser/spa categories exist —
# service.beauty covers them. Niches ABSENT here have no honest
# category at all: repair (craft=builder), photo (craft=photographer)
# and yoga (sport=yoga) lose most of their tag set in translation —
# the client raises "no category mapping" and the chain falls through
# to Overpass, whose tag coverage is complete.
NICHE_GEOAPIFY_CATEGORIES: dict[str, list[str]] = {
    "coffee": ["catering.cafe"],
    "cafe": ["catering.restaurant", "catering.cafe"],
    "flowers": ["commercial.florist"],
    "fitness": ["sport.fitness"],
    "salon": ["service.beauty"],
    "barbershop": ["service.beauty"],
    "spa": ["service.beauty.spa", "leisure.spa"],
    "cosmetology": ["service.beauty"],
    "dental": ["healthcare.dentist"],
    "kids": ["childcare.kindergarten", "commercial.toy_and_game"],
    "clothes": ["commercial.clothing"],
    "pet": ["pet.shop", "pet.veterinary"],
    "auto": ["service.vehicle.car_wash", "service.vehicle.repair.car"],
    "furniture": ["commercial.furniture_and_interior"],
}

# Niche OSM tag set -> Geoapify categories, keyed by the whole tag set:
# `amenity=cafe` means catering.cafe for the coffee niche but reaches
# catering.restaurant too for the cafe niche — the set keeps it intact.
TAGSET_TO_GEOAPIFY: dict[frozenset, list[str]] = {
    frozenset(osm_tags): NICHE_GEOAPIFY_CATEGORIES[slug]
    for slug, osm_tags in NICHE_OSM_TAGS.items()
    if slug in NICHE_GEOAPIFY_CATEGORIES
}

# Geoapify bulk paging: pages are capped at 500 features server-side,
# and dense categories silently truncate at a page boundary — a cell
# that stops exactly on 500 is subdivided, deepest 4 splits.
GEOAPIFY_CELL_MAX_PAGES = 20
GEOAPIFY_SUBDIVIDE_DEPTH = 4

# Degrees of latitude per metre — constant everywhere on Earth;
# used by the POI adjacency bounding-box prefilter.
LAT_DEGREES_PER_M = 1 / 111_320

# Redis key namespace for the geo response cache — keeps provider blobs
# separate from Celery's own keys on the shared instance.
GEO_CACHE_KEY_PREFIX = "geo:"

# Credential query params httpx would otherwise print in request logs —
# the log filter masks `name=***` before emission.
LOG_SECRET_PARAM_RE = re.compile(r"(apiKey|api_key|access_token)=[\w\-]+")
# Bot API carries the token in the path, not a query param.
LOG_SECRET_PATH_RE = re.compile(r"/bot[^/]+")

# Channel types that render with a label — phone/other pass the value bare.
CONTACT_LABELS = {
    "telegram": "Telegram",
    "whatsapp": "WhatsApp",
    "email": "e-mail",
    "vk": "VK",
    "max": "MAX",
}

# Fallback pitch when a pair has no template of its own.
DEFAULT_PITCH_TEMPLATE = (
    "Добрый день! Меня зовут {author}, у меня {from_niche}{from_business} "
    "по соседству с вами. Наши клиенты — одна аудитория, поэтому предлагаю "
    "простую механику взаимных рекомендаций: {offer}. "
    "Это бесплатный канал новых клиентов для нас обоих. "
    "Готов рассказать детали за 10 минут — подскажите, когда удобно?\n\n{contact}"
)

# Telegram bot text protocol: track codes, deep links, callback payloads.
TRACK_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
TELEGRAM_DEEP_LINK_PREFIX = "trk_"
TELEGRAM_CALLBACK_PREFIX = "trk"

# Proposal status → short Russian label in bot replies.
BOT_STATUS_LABELS = {
    "pending": "ожидает ответа",
    "accepted": "принято ✅",
    "declined": "отклонено ❌",
}


class Settings(BaseSettings):
    """Typed view over `.env` / process environment variables."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Containers need external binding; locally overridden via .env.
    API_HOST: str = "0.0.0.0"  # noqa: S104
    # PaaS hostings (Render, Railway, Fly) inject the port as PORT.
    API_PORT: int = Field(
        default=8000, validation_alias=AliasChoices("API_PORT", "PORT")
    )

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    # Dev default matching .env.example; production values come from env.
    DB_PASSWORD: str = "postgres"  # noqa: S105
    DB_NAME: str = "partnerfinder"
    # A full URL overrides the assembled one (managed DB on deploy).
    DATABASE_URL: str | None = None

    DB_POOL_PRE_PING: bool = True

    FRONTEND_DIR: str = str(REPO_ROOT / "frontend")

    # External URL baked into QR codes and share links. The request's own
    # base URL resolves to localhost on a dev machine — a phone scanning
    # the QR cannot reach it, so deployments set the public origin here.
    PUBLIC_BASE_URL: str | None = Field(
        default=None,
        validation_alias=AliasChoices("PUBLIC_BASE_URL", "RENDER_EXTERNAL_URL"),
    )

    # OpenStreetMap: Nominatim and Overpass are rate-limited public APIs,
    # so every response is cached in Redis.
    OSM_NOMINATIM_URL: str = "https://nominatim.openstreetmap.org/search"
    # Overpass mirrors are queried in parallel — first success wins,
    # so dead instances never slow the request down. Only planet-wide
    # mirrors belong here: regional ones (overpass.osm.ch etc.) answer
    # empty outside their extract and would win the race with nothing.
    OSM_OVERPASS_URLS: str = (
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter,"
        "https://overpass-api.de/api/interpreter,"
        "https://overpass.kumi.systems/api/interpreter,"
        "https://overpass.private.coffee/api/interpreter,"
        "https://overpass.nchc.org.tw/api/interpreter,"
        "https://overpass.openstreetmap.ru/api/interpreter"
    )
    OSM_USER_AGENT: str = "partner-za-5-minut/1.0"
    GEO_TIMEOUT_SECONDS: float = 20.0
    # Overpass-side query timeouts: live searches are small; city-bbox
    # downloads grind for minutes — the HTTP timeout must be even more
    # generous than the query's, or httpx cancels a working mirror.
    OVERPASS_LIVE_TIMEOUT_S: int = 15
    OVERPASS_BULK_TIMEOUT_S: int = 120
    OVERPASS_BULK_HTTP_TIMEOUT_S: int = 150
    GEO_CACHE_TTL_DAYS: int = 30
    # Stale window: after the fresh TTL an entry only serves the degraded
    # fallback (providers down), then Redis evicts the key entirely —
    # bounded retention, no sweeper needed.
    GEO_CACHE_STALE_TTL_DAYS: int = 60
    NEARBY_RADIUS_M: int = 700
    NEARBY_LIMIT: int = 10
    # Address autocomplete candidates per keystroke batch.
    OSM_SUGGEST_LIMIT: int = 6
    # Nominatim reverse-lookup endpoint for POI addresses.
    OSM_NOMINATIM_LOOKUP_URL: str = "https://nominatim.openstreetmap.org/lookup"

    # Geoapify — commercial-grade provider on free tier (~3000 req/day),
    # first in the client chain; OSM mirrors stay as the backup.
    GEOAPIFY_API_KEY: str | None = None
    GEOAPIFY_BASE_URL: str = "https://api.geoapify.com"

    # Co-location measurement (Celery job): share of from-niche POIs with
    # a to-niche POI inside the radius, per city bbox (s, w, n, e).
    COLOCATION_RADIUS_M: int = 300
    COLOCATION_CITIES: dict[str, tuple[float, float, float, float]] = {
        "moscow": (55.55, 37.3, 55.95, 37.95),
        "ekb": (56.7, 60.35, 56.95, 60.85),
    }
    COLOCATION_STALE_HOURS: int = 24
    COLOCATION_REQUEST_PAUSE_S: float = 2.0
    COLOCATION_QUERY_ATTEMPTS: int = 4
    COLOCATION_RETRY_PAUSE_S: float = 15.0
    # Local nearby-search fallback gate: POI sets older than this stop
    # answering locally (provider path takes over). Wider than the job's
    # stale window so a couple of failed nightly runs don't flip users
    # back to rate-limited mirrors.
    POI_LOCAL_TTL_HOURS: int = 72

    # Celery broker (co-location collection job).
    REDIS_URL: str = "redis://localhost:6379/0"

    # Telegram: the bot container serves subscribe/list/untrack commands
    # while the API itself pushes view/response events via Bot API —
    # sendMessage needs only the token, no running bot. Without a token
    # the sender is a no-op and the bot process refuses to start.
    TELEGRAM_BOT_TOKEN: SecretStr | None = None
    TELEGRAM_BOT_USERNAME: str = ""
    TELEGRAM_API_BASE: str = "https://api.telegram.org"
    TELEGRAM_SEND_TIMEOUT_SECONDS: float = 10.0
    TELEGRAM_POLLING_TIMEOUT_SECONDS: int = 30
    TELEGRAM_STARTUP_ATTEMPTS: int = 3
    TELEGRAM_STARTUP_RETRY_DELAY_SECONDS: float = 5.0

    # MinIO/S3 for proposal logos. Dev defaults match docker-compose.
    # S3_REGION matters for hosted S3 (B2/R2 sign requests per-region);
    # MinIO ignores it.
    S3_ENDPOINT: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"  # noqa: S105 — dev default matching compose  # noqa: S106
    S3_BUCKET: str = "proposal-assets"
    S3_REGION: str = "us-east-1"
    S3_CONNECT_TIMEOUT: float = 5.0

    # Logo upload limits; coupon PDF uses bundled DejaVu fonts (Cyrillic).
    LOGO_ALLOWED_TYPES: frozenset[str] = frozenset(
        {"image/png", "image/jpeg", "image/webp"}
    )
    LOGO_MAX_BYTES: int = 2 * 1024 * 1024
    LOGO_MAX_SIDE: int = 512
    # Assets live inside the app package so paths resolve both in the
    # repo and inside the container image (WORKDIR layout differs).
    PDF_FONT_DIR: str = str(APP_DIR / "assets" / "fonts")
    COUPON_TEMPLATE_DIR: str = str(APP_DIR / "services" / "rendering" / "templates")

    @property
    def database_url(self) -> str:
        """Resolve the SQLAlchemy URL: explicit DATABASE_URL or DB_* parts.

        Managed hostings hand out `postgresql://` DSNs — swap the driver
        for asyncpg unless one is already specified.

        Returns:
            DSN in `postgresql+asyncpg://` form.
        """
        url = self.DATABASE_URL or (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )
        return url.replace("postgresql://", "postgresql+asyncpg://", 1).replace(
            "postgres://", "postgresql+asyncpg://", 1
        )


settings = Settings()
