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

Поднимаются семь сервисов: `db` (Postgres 16), `migrate` (Alembic),
`rustfs` (S3-совместимое хранилище логотипов; MinIO-образа больше нет
в публичном Docker Hub — RustFS говорит тем же API), `app` (FastAPI +
статика фронтенда), `redis` + `worker` + `beat` (Celery: сбор измерений
совместимости ниш при старте, если данных нет/устарели, и раз в сутки).
База знаний и bucket сидируются при первом старте автоматически.

## Локальная разработка

```bash
uv sync                         # зависимости (Python 3.12, uv)
docker compose up -d db rustfs  # Postgres + S3-хранилище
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
| POST | `/api/v1/proposals/{id}/respond` | принять/отклонить (first-write-wins → 409) |
| POST | `/api/v1/proposals/{id}/logo` | загрузить логотип (PNG/JPEG/WebP → S3) |
| GET | `/api/v1/proposals/{id}/logo` | отдать логотип |
| GET | `/api/v1/proposals/{id}/qr.png` | QR-код на share-ссылку |
| GET | `/api/v1/proposals/{id}/download` | PDF-купон для печати (WeasyPrint) |

OpenAPI-документация: `/docs` на запущенном приложении.

## Архитектура

```
frontend/          Vue 3 через CDN, hash-router, без сборки
backend/app/
  api/v1/          тонкие роутеры + DI (deps.py)
  services/        use cases: catalog, nearby, proposal
    rendering/     слой рендеринга под use cases: pitch (Jinja-шаблон
                   письма), qr, coupon (HTML-шаблон → WeasyPrint PDF)
  domain/          исключения (HTTPException-наследники), proposal_status
  infrastructure/
    persistence/   models/ (файл на сущность), repositories/ (файл на
                   репозиторий), catalog.json + seeder
    geo/           GeoSearchClient (ABC) + OsmClient (Nominatim + Overpass)
    storage/       ObjectStorage (ABC) + MinioStorage (S3: RustFS/MinIO)
  tasks/           Celery app + задача refresh_colocations (beat: daily)
  core/            settings.py, container.py (композиционный корень)
migrations/        Alembic (async)
```

Стек: FastAPI + Postgres + SQLModel, полностью async (asyncpg,
`httpx.AsyncClient`, async Alembic). Фронтенд отдаётся как статика
тем же процессом.

Данные трёх слоёв: **база знаний** (ниши, матрица синергий, механики,
шаблоны питчей) — курируемый контент в `catalog.json`; **геоданные** —
живые, из OpenStreetMap (Nominatim геокодит адрес, Overpass ищет бизнесы
в радиусе; цепочка зеркал с fallback, ответы кэшируются в `geo_cache`);
**измерения** — Celery-задача выгружает POI каждой ниши из Overpass
(`out center`, лёгкие запросы — тяжёлые `around` выбивали квоту зеркал),
складывает в `niche_pois` и считает долю точек ниши А, у которых в 300 м
есть ниша Б, SQL-запросом в Postgres → `niche_colocations`;
`/niches/{slug}/partners` отдаёт измеренный score вместо курируемого,
когда измерение свежее (fallback — каталожная оценка).

## Проверки

```bash
uv run pytest                 # 33 теста; Postgres — одноразовый testcontainer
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
