"""Application settings and constants loaded from the environment.

Fields are UPPER_CASE constants; the module-level `settings` instance is the
single importable source of configuration — import it where needed.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]

# Маппинг «наша ниша партнёра → теги OSM» для поиска реальных бизнесов рядом.
# Только справочник внешней интеграции; предметный контент живёт в catalog.json.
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


class Settings(BaseSettings):
    """Typed view over `.env` / process environment variables."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Containers need external binding; locally overridden via .env.
    API_HOST: str = "0.0.0.0"  # noqa: S104
    API_PORT: int = 8000

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    # Dev default matching .env.example; production values come from env.
    DB_PASSWORD: str = "postgres"  # noqa: S105
    DB_NAME: str = "partnerfinder"
    # Полный URL переопределяет сборку из частей (managed БД на деплое).
    DATABASE_URL: str | None = None

    FRONTEND_DIR: str = str(REPO_ROOT / "frontend")

    # OpenStreetMap: Nominatim + Overpass — публичные API с лимитами,
    # поэтому все ответы кэшируются в geo_cache.
    OSM_NOMINATIM_URL: str = "https://nominatim.openstreetmap.org/search"
    # Список зеркал Overpass через запятую — основной инстанс часто деградирует.
    OSM_OVERPASS_URLS: str = (
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter,"
        "https://overpass-api.de/api/interpreter,"
        "https://overpass.kumi.systems/api/interpreter,"
        "https://overpass.private.coffee/api/interpreter"
    )
    OSM_USER_AGENT: str = "partner-za-5-minut/1.0"
    GEO_TIMEOUT_SECONDS: float = 20.0
    GEO_CACHE_TTL_DAYS: int = 30
    NEARBY_RADIUS_M: int = 700
    NEARBY_LIMIT: int = 10

    @property
    def database_url(self) -> str:
        """Resolve the SQLAlchemy URL: explicit DATABASE_URL or DB_* parts.

        Managed-хостинги отдают DSN как `postgresql://` — драйвер
        подменяем на asyncpg, если он не указан явно.

        Returns:
            DSN в формате `postgresql+asyncpg://`.
        """
        url = self.DATABASE_URL or (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )
        return url.replace("postgresql://", "postgresql+asyncpg://", 1).replace(
            "postgres://", "postgresql+asyncpg://", 1
        )


settings = Settings()
