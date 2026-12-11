"""Use case: реальные бизнесы-партнёры рядом с адресом пользователя."""

import math

from app.core.settings import NICHE_OSM_TAGS, Settings
from app.domain.exceptions import NotFoundError
from app.infrastructure.geo.client import GeoSearchClient
from app.infrastructure.persistence.repositories import (
    CatalogRepository,
    GeoCacheRepository,
)
from app.schemas.nearby import NearbyOut, NearbyPlace


class NearbyService:
    """Геокод → поиск рядом → отсев безымянных, сортировка по дистанции."""

    def __init__(
        self,
        config: Settings,
        geo_client: GeoSearchClient,
        catalog_repo: CatalogRepository,
        geo_cache_repo: GeoCacheRepository,
    ) -> None:
        """Wire settings, geo client and persistence.

        Args:
            config: Настройки (радиус, лимит, TTL кэша).
            geo_client: Клиент внешнего geo-провайдера.
            catalog_repo: Репозиторий справочника ниш.
            geo_cache_repo: Кэш ответов внешних API.
        """
        self._config = config
        self._geo_client = geo_client
        self._catalog_repo = catalog_repo
        self._geo_cache_repo = geo_cache_repo

    async def find_places(self, address: str, niche_slug: str) -> NearbyOut:
        """Find named businesses of the partner niche near the address.

        Args:
            address: Адрес бизнеса пользователя в свободной форме.
            niche_slug: Слаг ниши-партнёра (кого ищем рядом).

        Returns:
            Разрешённый адрес и отсортированные по дистанции места.

        Raises:
            NotFoundError: Ниша неизвестна или адрес не удалось разрешить.
        """
        niche = await self._catalog_repo.find_niche(niche_slug)
        if niche is None:
            raise NotFoundError(f"niche '{niche_slug}'")

        tags = NICHE_OSM_TAGS.get(niche_slug, [])
        geo = await self._geocode_cached(address)
        if geo is None:
            raise NotFoundError(f"address '{address}'")

        elements = await self._overpass_cached(geo["lat"], geo["lon"], tags, niche_slug)
        places = self._to_places(elements, geo["lat"], geo["lon"], tags)
        return NearbyOut(
            query=address,
            resolved_address=geo["display"],
            places=places[: self._config.NEARBY_LIMIT],
        )

    async def _geocode_cached(self, address: str) -> dict | None:
        """Geocode with cache; misses and negatives both cached upstream.

        Args:
            address: Адрес в свободной форме.

        Returns:
            dict с lat/lon/display или None при промахе геокодера.
        """
        cache_key = "geo:" + address.strip().lower()
        cached = await self._geo_cache_repo.get_payload(cache_key)
        if cached is not None:
            return cached or None

        geo = await self._geo_client.geocode(address)
        # Пустой результат тоже кэшируем (sentinel {}), чтобы не дёргать API.
        await self._geo_cache_repo.put_payload(cache_key, geo or {})
        return geo

    async def _overpass_cached(
        self, lat: float, lon: float, tags: list[tuple[str, str]], niche_slug: str
    ) -> list[dict]:
        """Query Overpass with a rounded-coordinate cache key.

        Args:
            lat: Широта центра поиска.
            lon: Долгота центра поиска.
            tags: OSM-теги категории партнёра.
            niche_slug: Слаг ниши (часть ключа кэша).

        Returns:
            Сырые элементы Overpass.
        """
        grid_lat, grid_lon = round(lat, 3), round(lon, 3)
        cache_key = f"ovp:{niche_slug}:{grid_lat}:{grid_lon}:{self._config.NEARBY_RADIUS_M}"

        cached = await self._geo_cache_repo.get_payload(cache_key)
        if cached is not None:
            return cached

        elements = await self._geo_client.find_places(
            lat, lon, tags, self._config.NEARBY_RADIUS_M
        )
        await self._geo_cache_repo.put_payload(cache_key, elements)
        return elements

    def _to_places(
        self,
        elements: list[dict],
        lat: float,
        lon: float,
        tags: list[tuple[str, str]],
    ) -> list[NearbyPlace]:
        """Keep named elements with coordinates and sort by distance.

        Args:
            elements: Сырые элементы Overpass.
            lat: Широта центра.
            lon: Долгота центра.
            tags: Теги категории для подписи места.

        Returns:
            Готовые NearbyPlace, ближайшие первыми.
        """
        places: list[NearbyPlace] = []
        for element in elements:
            el_tags = element.get("tags") or {}
            name = el_tags.get("name")
            el_lat = element.get("lat") or element.get("center", {}).get("lat")
            el_lon = element.get("lon") or element.get("center", {}).get("lon")
            if not name or el_lat is None or el_lon is None:
                continue

            category = next(
                (f"{k}={v}" for k, v in tags if el_tags.get(k) == v), "бизнес"
            )
            places.append(
                NearbyPlace(
                    name=name,
                    category=category,
                    distance_m=self._haversine_m(
                        lat, lon, float(el_lat), float(el_lon)
                    ),
                    address=self._format_address(el_tags),
                )
            )

        places.sort(key=lambda place: place.distance_m)
        return places

    @staticmethod
    def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
        """Distance between two coordinates in meters.

        Args:
            lat1: Широта первой точки.
            lon1: Долгота первой точки.
            lat2: Широта второй точки.
            lon2: Долгота второй точки.

        Returns:
            Расстояние в метрах.
        """
        earth_r = 6_371_000
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return int(2 * earth_r * math.asin(math.sqrt(a)))

    @staticmethod
    def _format_address(tags: dict) -> str | None:
        """Build a short address from OSM addr:* tags.

        Args:
            tags: Теги элемента Overpass.

        Returns:
            «Улица, дом», только улица или None.
        """
        street = tags.get("addr:street")
        house = tags.get("addr:housenumber")
        if street and house:
            return f"{street}, {house}"
        return street
