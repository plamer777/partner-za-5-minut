# Партнёр за 5 минут

Интерактивный конструктор партнёрских предложений для локального бизнеса.
Предприниматель проходит короткий мастер — и получает готовое предложение
о кросс-маркетинге с ссылкой, которую можно переслать соседнему бизнесу
в Telegram.

**Сценарий:** ниша → подходящие смежные бизнесы → механика сотрудничества →
реальные компании рядом с вашим адресом (OpenStreetMap/Geoapify) → карточка
предложения с share-ссылкой и Telegram-уведомлениями для создателя.

| Шаг 1 · ниша | Шаг 2 · партнёры | Шаг 3 · механика | Предложение |
|---|---|---|---|
| ![step1](docs/screenshots/step1-niche.png) | ![step2](docs/screenshots/step2-partners.png) | ![step3](docs/screenshots/step3-mechanics.png) | ![proposal](docs/screenshots/proposal.png) |

## Быстрый старт (Docker)

```bash
cp .env.example .env        # дефолты рабочие
docker compose up -d --build
# → http://localhost:8080   (порт — APP_PORT в .env)
```

Цепочка сервисов: `db` (Postgres 16, healthy) → `migrate` (Alembic) →
`seed` (каталог + измеренная статистика связок) → `app` (FastAPI +
статика фронтенда). Параллельно поднимается `test` — полный pytest-прогон
в контейнере через testcontainers; **app не стартует, пока suite не
зелёный**. Также `redis` + `worker` + `beat` (Celery: обновление
измерений совместимости ниш при старте и раз в сутки) и `rustfs`
(S3-совместимое хранилище логотипов).

Telegram-бот — под профилем: `docker compose --profile telegram up -d bot`
(нужны `TELEGRAM_BOT_TOKEN`/`TELEGRAM_BOT_USERNAME` в `.env`).

## Локальная разработка

```bash
uv sync                          # зависимости (Python 3.12, uv)
docker compose up -d db rustfs redis
cp .env.example .env
cd backend && uv run alembic upgrade head
cd backend && uv run python -m app.seed && uv run python main.py
```

## API

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/health` | liveness |
| GET | `/api/v1/niches` | каталог ниш |
| GET | `/api/v1/niches/{slug}/partners` | смежные бизнесы для ниши |
| GET | `/api/v1/mechanics?from_slug=…&to_slug=…` | механики под связку |
| GET | `/api/v1/nearby/suggest?q=…` | подсказки адресов |
| GET | `/api/v1/nearby?address=…&niche=…` | реальные бизнесы рядом |
| POST | `/api/v1/proposals` | собрать предложение → `{id, creator_key, track_code}` |
| POST | `/api/v1/proposals/preview-pitch` | превью письма до создания |
| GET | `/api/v1/proposals/{id}` | публичная карточка (+счётчик просмотров); `?creator_key=` → режим создателя |
| PATCH | `/api/v1/proposals/{id}` | правка карточки (только создатель) |
| POST | `/api/v1/proposals/{id}/respond` | принять/отклонить (first-write-wins → 409) |
| POST/GET | `/api/v1/proposals/{id}/logo` | логотип (PNG/JPEG/WebP → S3) |
| GET | `/api/v1/proposals/{id}/qr.png` | QR-код на share-ссылку |
| GET | `/api/v1/proposals/{id}/download` | PDF-купон для печати (WeasyPrint) |
| GET | `/api/v1/proposals/{id}/invitation` | приглашение для партнёра |

OpenAPI-документация: `/docs` на запущенном приложении.

## Архитектура

```
frontend/          Vue 3 через CDN, hash-router, без сборки
backend/app/
  api/v1/          тонкие роутеры + DI (deps.py)
  services/        use cases: catalog, nearby, proposal, colocation,
                   tracking; proposal_refs (бандл связанных сущностей)
    rendering/     рендереры под use cases: pitch, qr, coupon (Jinja
                   HTML → WeasyPrint), invitation, logo + templates/
    resolvers/     link_resolver — сборка share/bot ссылок
    notifying/     proposal_notifier — пуши в Telegram в момент
                   события (просмотр, ответ); дочерний объект сервиса
  bots/telegram/   бот подписок: core/ (container, factory, transport,
                   menu), actions/, handlers/, keyboards/, parsing/,
                   rendering/, guards/, main.py (polling-цикл)
  domain/          исключения (HTTPException-наследники), proposal_status
  infrastructure/
    persistence/   factory.py (PersistenceFactory — единственное место
                   создания engine/sessions), models/, repositories/,
                   seeding.py + catalog.json (база знаний),
                   stats_seeding.py + stats.json (измеренные проценты)
    geo/           GeoSearchClient (ABC) + GeoapifyClient + OsmClient
                   + GeoClientChain (ordered failover)
    storage/       ObjectStorage (ABC) + MinioStorage (S3: RustFS/B2)
  tasks/           Celery app + refresh_colocations (beat: daily)
  core/            settings.py, container.py (композиционный корень),
                   log_filters (маскировка секретов в логах)
  schemas/         Pydantic DTO запросов/ответов
  seed.py          entrypoint `python -m app.seed`
migrations/        Alembic (async)
```

Стек: FastAPI + Postgres + SQLModel, полностью async (asyncpg,
`httpx.AsyncClient`, async Alembic). Фронтенд отдаётся как статика
тем же процессом.

Данные трёх слоёв: **база знаний** (ниши, матрица синергий, механики,
шаблоны питчей) — курируемый контент в `catalog.json`; **геоданные** —
живые, из OSM/Geoapify (цепочка провайдеров с fallback, ответы
кэшируются в `geo_cache`); **измерения** — `stats.json` сидит готовые
проценты при деплое, а Celery-задача перевыгружает POI из Overpass
(`niche_pois`) и пересчитывает долю точек ниши А, у которых в 300 м
есть ниша Б, → `niche_colocations`; `/niches/{slug}/partners` отдаёт
измеренный score, когда он свеж (fallback — каталожная оценка).

## Telegram-уведомления

Создатель предложения получает `track_code` (в ответе `POST /proposals`
и в режиме `?creator_key=` — в публичную карточку не попадает) и может
подписаться в боте без ввода: deep-link
`https://t.me/<bot>?start=trk_<code>` подставляет код в `/start` сам.
Fallback — `/track <code>` или просто код текстом.

Бот умеет: `/list` (все отслеживаемые карточки + inline «Статус» /
«Открыть» / «Отписаться»), `/track`, `/untrack`, `/help`. Уведомления
событийные: сам API в момент засчитанного просмотра или ответа партнёра
шлёт `sendMessage` через `TelegramSender` — цикла опроса нет, бот нужен
только для входящих команд. Подписки — `telegram_subscriptions`
(proposal_id + chat_id, UNIQUE — повторная подписка идемпотентна).

Тексты/команды/аватарка для @BotFather — в `bot-assets/` (вне git).

## Проверки

```bash
uv run pytest                 # 108 тестов; Postgres — одноразовый testcontainer
uv run quality-gate changed   # строгая проверка изменённых файлов
uv run quality-gate all       # ruff, pylint, pyright, import-linter,
                              # semgrep, complexipy и др.
```

Тестовая БД поднимается одноразовым `postgres` в testcontainers —
dev-база из тестов недостижима.

## Деплой (Render, free tier)

`render.yaml` — blueprint одной кнопкой: free Postgres + free Key Value
(Redis-совместимый) + один Docker web-сервис, в котором `backend/start.sh`
гоняет миграции, сидеры и все процессы (app + worker + beat) внутри
одного контейнера.

```bash
# в Render: New → Blueprint → выбрать репозиторий
# секреты (sync: false) вбиваются в дашборде один раз:
#   GEOAPIFY_API_KEY, S3_* (Backblaze B2), TELEGRAM_* (опционально)
# PUBLIC_BASE_URL подхватывается из RENDER_EXTERNAL_URL сам.
```

После деплоя сервис доступен на `https://<имя>.onrender.com` (HTTPS из
коробки). Free-инстанс засыпает через 15 мин простоя — внешний пингер
(напр. cron-job.org на `/api/health`) держит его тёплым.
