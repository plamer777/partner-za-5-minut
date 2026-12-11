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
- `backend/app/services` — use cases (catalog, proposal, nearby, pitch)
- `backend/app/infrastructure/persistence` — SQLModel-модели, репозитории,
  `seeding.py` + `catalog.json` (база знаний: ниши, синергии, механики)
- `backend/app/infrastructure/geo` — `GeoSearchClient` (ABC) + `OsmClient`
- `backend/app/core/settings.py` — единый модуль настроек и констант
- `backend/app/core/container.py` — `Container`, композиционный корень
- `backend/app/domain` — доменные исключения (наследуют `HTTPException`)
- `backend/app/schemas` — Pydantic DTO запросов/ответов
- `backend/migrations` — Alembic (async, asyncpg); `backend/main.py` — вход
- `backend/tests` — зеркалит `backend/app/`; `fixtures/` и `helpers/` — пакеты

## Архитектурные конвенции

Следуем базовому контракту репозитория LinkedIn-Agent в урезанном под
размер проекта виде:

- Модели данных — только Pydantic (`BaseModel`) / SQLModel для таблиц.
  Иммутабельные результаты — `model_config = ConfigDict(frozen=True)`.
- По возможности классы вместо свободных функций; хелперы — приватные
  методы того класса, которому они принадлежат. Осознанные исключения —
  фреймворковые точки входа: FastAPI-хендлеры, Alembic hooks,
  pytest-фикстуры.
- Контракты на границах — `ABC` с `@abstractmethod` (`GeoSearchClient`).
- Создание экземпляров основных классов — только в `Container`
  (`app/core/container.py`) и внутри фабрик. Не `X()` в месте использования.
- Настройки и константы — `UPPER_CASE` поля в `app/core/settings.py`.
- Стек полностью async: `asyncpg` + `sqlmodel.ext.asyncio.session`,
  `httpx.AsyncClient`, async-эндпоинты и async Alembic. Sync I/O внутри
  async-путей запрещён — сначала настоящая async-реализация.
- API-слой тонкий: endpoint → service → repository. Бизнес-правила —
  в services, SQL — в repositories.
- Ошибки — доменные исключения, наследующие `fastapi.HTTPException`
  (`NotFoundError`→404, `ExternalServiceError`→502): стандартный обработчик
  FastAPI отдаёт код сам, catch-all в `main.py` закрывает 500.
- Код, docstrings, сообщения ошибок — только на английском; русский живёт
  в данных (catalog.json, шаблоны питчей) и во фронтенд-строках.
- Тесты — против векторов и failure modes: негативные сценарии пишутся
  первыми (см. `docs/PLAN.md`, раздел «Тестовая матрица»). Проверяем не
  «вернулась ли ошибка», а «не произошёл ли запрещённый эффект».
- Дубли — только на границах системы: сеть (OSM через respx / fake
  `GeoSearchClient`), БД заменяется одноразовым Postgres в testcontainers.
  Внутренние коллабораторы работают настоящими.
- Документация: методы — docstring в Google-стиле с `Args:`/`Returns:`/
  `Raises:`. Логические блоки внутри метода отделяются пустой строкой.
- Нейминг описывает сущность конкретно: `catalog_repo`, `geo_client`,
  `niche_slug` — не `repo`, `data`, `tmp`.
- Импорты на уровне модуля; импорт внутри функции — только с причиной в
  комментарии (проверяется pylint `import-outside-toplevel`).
- Метод называется действием: `find_niche`, `register_view`,
  `_to_places` — не существительным.
