# Партнёр за 5 минут

Интерактивный конструктор партнёрских предложений для локального бизнеса.
Предприниматель проходит короткий мастер — и получает готовое предложение
о кросс-маркетинге с ссылкой, которую можно переслать соседнему бизнесу
в Telegram.

**Сценарий:** ниша → подходящие смежные бизнесы → механика сотрудничества →
реальные компании рядом с вашим адресом (OpenStreetMap) → карточка
предложения с share-ссылкой.

| Шаг 1 · ниша | Шаг 2 · партнёры | Шаг 3 · механика | Предложение |
|---|---|---|---|
| ![step1](docs/screenshots/step1-niche.png) | ![step2](docs/screenshots/step2-partners.png) | ![step3](docs/screenshots/step3-mechanics.png) | ![proposal](docs/screenshots/proposal.png) |

## Быстрый старт (Docker)

```bash
cp .env.example .env        # дефолты рабочие
docker compose up -d --build
# → http://localhost:8000   (порт переопределяется APP_PORT в .env)
```

Поднимаются три сервиса: `db` (Postgres 16), `migrate` (Alembic),
`app` (FastAPI + статика фронтенда). База знаний сидируется при первом
старте автоматически.

## Локальная разработка

```bash
uv sync                     # зависимости (Python 3.12, uv)
docker compose up -d db     # только Postgres
cp .env.example .env
cd backend && uv run alembic upgrade head
cd backend && uv run python main.py   # → http://localhost:8000
```

## API

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/health` | liveness |
| GET | `/api/v1/niches` | каталог ниш |
| GET | `/api/v1/niches/{slug}/partners` | смежные бизнесы для ниши |
| GET | `/api/v1/niches/{from}/{to}/mechanics` | механики под связку |
| GET | `/api/v1/nearby?address=…&niche=…` | реальные бизнесы рядом (OSM) |
| POST | `/api/v1/proposals` | собрать предложение → `{id, share_path}` |
| GET | `/api/v1/proposals/{id}` | карточка предложения (+счётчик просмотров) |

OpenAPI-документация: `/docs` на запущенном приложении.

## Архитектура

```
frontend/          Vue 3 через CDN, hash-router, без сборки
backend/app/
  api/v1/          тонкие роутеры + DI (deps.py)
  services/        use cases: catalog, nearby, proposal, pitch
  domain/          исключения (HTTPException-наследники)
  infrastructure/
    persistence/   SQLModel-модели, репозитории, catalog.json + seeder
    geo/           GeoSearchClient (ABC) + OsmClient (Nominatim + Overpass)
  core/            settings.py, container.py (композиционный корень)
migrations/        Alembic (async)
```

Стек: FastAPI + Postgres + SQLModel, полностью async (asyncpg,
`httpx.AsyncClient`, async Alembic). Фронтенд отдаётся как статика
тем же процессом.

Данные двух слоёв: **база знаний** (ниши, матрица синергий, механики,
шаблоны питчей) — курируемый контент в `catalog.json`; **геоданные** —
живые, из OpenStreetMap (Nominatim геокодит адрес, Overpass ищет бизнесы
в радиусе; цепочка зеркал с fallback, ответы кэшируются в `geo_cache`).

## Проверки

```bash
uv run pytest                 # 19 тестов; Postgres — одноразовый testcontainer
uv run quality-gate all       # ruff, pylint, pyright, import-linter,
                              # semgrep, complexipy и др.
```

Тестовая матрица и план: `docs/PLAN.md`, конвенции: `AGENTS.md`.

## Деплой

Один Dockerfile в корне — приложение, миграции и статика в одном образе.
Нужен Postgres 16+ и переменные окружения из `.env.example`
(`DATABASE_URL` может задаться целиком для managed-БД).

Бесплатный вариант: Neon/Supabase (Postgres) + Render/Koyeb (web-сервис,
build из Dockerfile). Перед запуском приложения прогнать
`alembic upgrade head`.
