# План реализации «Партнёр за 5 минут»

Дедлайн: 15.12. Стек: FastAPI + Postgres + SQLModel + Pydantic; фронт —
Vue 3 через CDN (без сборки), статика отдаётся FastAPI.

## Продукт в одном абзаце

Мастер из 4 шагов: ниша → партнёрские связки (почему подходят, score) →
механика + оффер → (опц.) реальные бизнесы рядом через OSM → карточка
предложения с уникальной ссылкой `/p/{id}` и текстом питча для пересылки
в Telegram. Виральность: получатель ссылки сам проходит мастер.

## Этапы

### Этап 0 — Инфраструктура ✅
- uv, pyproject, .env/.env.example, quality-gate.toml, .gitignore
- backend/ + frontend/ layout, alembic, docker-compose, Dockerfile
- Проверка: `uv sync`, `uv run quality-gate doctor`, `config validate`

### Этап 1 — Persistence и база знаний
- SQLModel-модели: niches, partner_fits, mechanics, fit_mechanics,
  proposals, geo_cache
- catalog.json (17 ниш, 8 механик, ~43 связки) + CatalogSeeder
- Alembic env + миграция 0001_init
- Репозитории: CatalogRepository, ProposalRepository, GeoCacheRepository
- **Проверка:** `alembic upgrade head` на чистой БД; сид идемпотентен

### Этап 2 — Catalog API
- GET /api/v1/niches, /niches/{slug}/partners, /mechanics?from&to
- Container + deps.py + exception handlers (NotFoundError→404)
- **Проверка:** pytest API-тесты, swagger /docs

### Этап 3 — Proposals API
- POST /api/v1/proposals → карточка + share_path
- GET /api/v1/proposals/{id} → карточка + счётчик просмотров
- PitchRenderer: шаблон механики + подстановка оффера/адресата/автора
- **Проверка:** pytest — создание, питч с подстановками, views++

### Этап 4 — Nearby (OSM-интеграция)
- OsmClient (sync httpx): Nominatim geocode + Overpass nwr around
- NearbyService: кэш в geo_cache (геокод + overpass, TTL 30d), отсев
  безымянных элементов, сортировка по haversine
- GET /api/v1/nearby?address&niche_slug
- **Проверка:** respx-моки Nominatim/Overpass; live-тест под маркером

### Этап 5 — Фронтенд
- index.html + app.js (Vue 3 CDN) + style.css — тёплая тёмная палитра
  в духе их сайта (#1a140f)
- Мастер: ниша → связки → механика + оффер → адрес (опц.) → результат
- Страница предложения `/#/p/{id}` — карточка + кнопка «копировать»
- **Проверка:** ручной прогон в браузере + `impeccable detect` на URL

### Этап 6 — Финалка
- `uv run pytest`, `uv run quality-gate all`
- `docker compose up -d --build` — e2e прогон API + фронта
- README (что это, как запустить, скрин потока)
- Деплой: бесплатный вариант (Render/Koyeb + Neon) или compose для ревьюера
- Ответы на 5 вопросов анкеты

### Stretch (если останется время)
- Telegram-бот (aiogram) поверх API
- LLM-персонализация питча поверх шаблона (свободный ключ)

## Тестовая матрица (негативные сценарии — первыми)

### Seeding / persistence
- [ ] повторный `seed_if_empty()` не дублирует записи (идемпотентность)
- [ ] миграции upgrade head → downgrade → upgrade на пустой БД
- [ ] `find_niche("nope")` → None, `find_partner_fit(unknown pair)` → None

### Catalog API
- [ ] `/niches/unknown/partners` → 404
- [ ] `/mechanics?from=x&to=y` с несуществующей парой → 404
- [ ] `/mechanics` с неизвестным slug → 404
- [ ] partners отсортированы по score desc

### Proposals API
- [ ] POST с неизвестным from_slug/to_slug/mechanic_slug → 404
- [ ] POST на пару без fit → 404
- [ ] POST с механикой, не рекомендованной паре → дефолтный шаблон (не падает)
- [ ] POST с offer_text > 200 символов → 422
- [ ] GET несуществующего proposal → 404
- [ ] повторный GET увеличивает views на +1, данные не меняются
- [ ] питч без to_business_name подставляет название ниши, без author — «владелец бизнеса»

### Nearby (respx на httpx)
- [ ] геокод пустой → 404, бизнеса рядом НЕ ищем (call_count overpass == 0)
- [ ] Overpass 500/timeout → 502
- [ ] элементы без name отфильтрованы; без координат — тоже
- [ ] повторный запрос — из кэша, сеть не дёргается (call_count == 1)
- [ ] ниша без маппинга тегов → пустой places (не падает)
- [ ] неизвестная ниша → 404
- [ ] сортировка по distance_m

### Frontend (ручная проверка)
- [ ] пустой шаг не даёт пройти дальше
- [ ] share-ссылка открывает карточку в новой вкладке/у другого юзера
- [ ] мобильная ширина 360px
- [ ] `impeccable detect` — 0 blocking anti-patterns
