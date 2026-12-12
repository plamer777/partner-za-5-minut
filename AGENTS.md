# Партнёр за 5 минут

Тестовое задание для «Бизнес пА-новому» (студия роста прибыли Семёна Панова).
Интерактивный инструмент: предприниматель выбирает нишу → получает
партнёрские связки с механиками и готовым текстом предложения → находит
реальные бизнесы рядом через OSM → генерирует карточку предложения с
share-ссылкой для пересылки партнёру в Telegram.

План реализации и сценарии проверки: `docs/PLAN.md`.

## Setup

```bash
uv sync                       # зависимости + dev-группа (включая quality-gate)
docker compose up -d db       # PostgreSQL 16
cp .env.example .env          # дефолты рабочие, править не обязательно
cd backend && uv run alembic upgrade head   # миграции
cd backend && uv run python main.py         # входная точка backend/main.py
# или всё целиком: docker compose up -d --build (db + migrate + app)
```

Фронтенд — статика (`frontend/`), отдаётся FastAPI с `/`: Vue 3 через CDN,
без сборки и node.

## Тестовая база

Интеграционные тесты БД поднимают одноразовый `postgres:16-alpine` в
testcontainers и удаляют его после сессии — dev-база из тестов недостижима.
Без Docker persistence-тесты скипаются, остальные работают.

## Команды

```bash
uv run pytest                          # тесты; БД — одноразовый контейнер (нужен Docker)
uv run quality-gate changed --fix      # safe-fixes + строгая проверка изменённого
uv run quality-gate changed            # проверка изменённых файлов
uv run quality-gate all                # полный прогон перед завершением задачи
```

`codex-quality-checker` установлен как dev-зависимость (`[all]` extras) —
все анализаторы живут в `.venv`. Из-за конфликта `semgrep→opentelemetry-api~=1.37`
с `fastapi>=0.150→otel>=1.44` fastapi зафиксирован на `>=0.140,<0.150`.

## Структура

- `backend/app/api/v1` — HTTP endpoints, без бизнес-логики (`deps.py` — DI)
- `backend/app/services` — use cases (catalog, proposal, nearby);
  `backend/app/services/rendering` — слой рендеринга под use cases:
  файл на рендерер (`pitch`, `qr`, `coupon` — Jinja HTML → WeasyPrint)
  + `templates/`; рендереры оркестрируются сервисами, а не сами сервисы
- `backend/app/infrastructure/persistence` — `models/` (файл на сущность
  + `base.py`), `repositories/` (файл на репозиторий), `seeding.py` +
  `catalog.json` (база знаний: ниши, синергии, механики)
- `backend/app/infrastructure/geo` — `GeoSearchClient` (ABC) +
  `GeoapifyClient` (основной при заданном GEOAPIFY_API_KEY) + `OsmClient`
  + `GeoClientChain` (ordered failover; собирается в Container)
- `backend/app/infrastructure/storage` — `StorageClient` (ABC) +
  `MinioStorage` (S3: RustFS в compose); sync SDK → `asyncio.to_thread`
- `backend/app/infrastructure/cache` — `GeoCacheStore` (ABC) +
  `RedisGeoCache` (тот же Redis, что и брокер Celery); кэш ответов
  провайдеров, раньше таблица geo_cache
- `backend/app/core/settings.py` — единый модуль настроек и констант
- `backend/app/core/container.py` — `Container`, композиционный корень
- `backend/app/domain` — доменные исключения (`DomainError` + наследники
  с `status_code`/`detail`), доменные enum (`proposal_status.py`)
- `backend/app/schemas` — Pydantic DTO запросов/ответов
- `backend/migrations` — Alembic (async, asyncpg); `backend/main.py` — вход
- `backend/tests` — зеркалит `backend/app/`; `fixtures/` и `helpers/` — пакеты

## Архитектурные конвенции

Следуем базовому контракту репозитория LinkedIn-Agent:

- Сущности распределяются по своим пакетам: модели → `models/`,
  репозитории → `repositories/`, рендереры → `services/rendering/`,
  enum → `domain/`, хранилище → `infrastructure/storage/`. Один файл не
  смешивает разные ответственности — посторонних функций/enum/классов
  «рядом» не живёт, каждая сущность в своём файле по назначению.
- Модели данных — только Pydantic (`BaseModel`) / SQLModel для таблиц.
  Иммутабельные результаты — `model_config = ConfigDict(frozen=True)`.
- По возможности классы вместо свободных функций; хелперы — приватные
  методы того класса, которому они принадлежат. Осознанные исключения —
  фреймворковые точки входа: FastAPI-хендлеры, Alembic hooks,
  pytest-фикстуры.
- Контракты на границах — `ABC` с `@abstractmethod` (`GeoSearchClient`,
  `StorageClient`), не `Protocol`: реализации находятся через наследование.
- Создание экземпляров основных классов — только в `Container`
  (`app/core/container.py`) и внутри фабрик. Не `X()` в месте использования.
- Настройки и константы — `UPPER_CASE` поля в `app/core/settings.py`.
- Стек полностью async: `asyncpg` + `sqlmodel.ext.asyncio.session`,
  `httpx.AsyncClient`, async-эндпоинты и async Alembic. Sync-only I/O
  внутри async-путей — `asyncio.to_thread` (minio SDK, Pillow, WeasyPrint),
  а не блокировка цикла.
- API-слой тонкий: endpoint → service → repository. Бизнес-правила —
  в services, SQL — в repositories.
- Ошибки слоят по границам. Инфраструктура кидает свои типы без HTTP:
  `GeoProviderError` (geo), `StorageError`/`StorageObjectMissing` (S3),
  `PersistenceError` (БД, commit оборачивается `commit_or_raise`),
  `CacheError` (Redis). Сервисы переводят их в доменные `DomainError`
  (`NotFoundError`→404, `ConflictError`→409, `ValidationError`→422,
  `ExternalServiceError`→502) — обычные классы с `status_code`/`detail`,
  хендлер в `main.py` рендерит ответ, catch-all закрывает 500.
- Гонки на записи решаются в БД, не в коде: first-write-wins — условный
  `UPDATE ... WHERE status = pending` (`set_status_if_pending`), не
  «прочитал → проверил → записал».
- Код, docstrings, сообщения ошибок — только на английском; русский живёт
  в данных (catalog.json, шаблоны питчей, coupon.html) и во
  фронтенд-строках.
- Тесты — против векторов и failure modes: негативные сценарии пишутся
  первыми (см. `docs/PLAN.md`, раздел «Тестовая матрица»). Проверяем не
  «вернулась ли ошибка», а «не произошёл ли запрещённый эффект»
  (`call_count == 0`). Каталог пропускаемых проблем — скилл `test-craft`.
- Тесты раскладываются по ролям и пакетам: `helpers/` — дубли, билдеры,
  константы (`doubles.py`, `builders.py`, `data.py`); `fixtures/` —
  фикстуры по ролям; `conftest.py` ре-экспортирует фикстуры
  (`pytest_plugins` во вложенных conftest не используем).
- Дубли — только на границах системы: сеть (OSM через respx / fake
  `GeoSearchClient`), хранилище (fake `StorageClient`), БД заменяется
  одноразовым Postgres в testcontainers. Внутренние коллабораторы
  работают настоящими (рендереры, мапперы) — тест покрывает стык.
- Документация: методы — docstring в Google-стиле с `Args:`/`Returns:`/
  `Raises:`. Логические блоки внутри метода отделяются пустой строкой —
  ветки на разные действия, guard-блоки, сборка результата.
- Нейминг описывает сущность конкретно: `catalog_repo`, `geo_client`,
  `niche_slug` — не `repo`, `data`, `tmp`. Дубли — с `fake_`-префиксом.
- Импорты на уровне модуля; импорт внутри функции — только с причиной в
  комментарии (проверяется pylint `import-outside-toplevel`).
- Метод называется действием: `find_niche`, `register_view`,
  `_to_places` — не существительным. `@property` — только где метод
  действительно отдаёт состояние без параметров.

## Проверка фронтенда

Инструменты дизайна глобальные: `impeccable` (детектор anti-patterns).
Перед сдачей UI-задачи:

- `npx -y impeccable@latest detect http://localhost:8080` — сканировать URL
  живого сервера, не исходники; ноль anti-patterns — обязательное условие.
- Каждый затронутый роут — на ширинах 320/390/768/1280:
  `document.scrollingElement.scrollWidth === clientWidth`, без
  горизонтальной прокрутки и переполнения контента.

## Независимый ревью (Gauntlet)

Для значимых задач билдер и критик — разные проходы: критик смотрит
артефакт (diff, тесты, страницу в браузере), а не отчёт билдера.
Процедура — глобальный скилл `independent-review`. Вердикт:
`BLOCKER | MAJOR | MINOR — file:line — что не так — как воспроизвести`;
ревьюер не правит код, фиксит билдер.
