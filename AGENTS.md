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
# или всё целиком: docker compose up -d --build
#   цепочка: db → migrate → seed (каталог + статистика) → test (pytest
#   в контейнере, гейтит app) → app/worker/beat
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
- `backend/app/infrastructure/persistence` — `factory.py`
  (`PersistenceFactory` — единственное место создания engine/sessions:
  ленивые `engine`/`sessions`, `get_session()`, `close()`; используется
  `Container`, `BotContainer` и тестовыми фикстурами),
  `models/` (файл на сущность
  + `base.py`), `repositories/` (файл на репозиторий), `seeding.py` +
  `catalog.json` (база знаний: ниши, синергии, механики),
  `stats_seeding.py` + `stats.json` (измеренные проценты связок —
  `niche_colocations`, ~84 строки; сырые `niche_pois` не сидятся —
  регенерируемый кэш, beat-таск дозальёт)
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
- `backend/app/services/resolvers` — резолверы (публичные QR/share-ссылки);
  дочерние объекты сервисов живут в именованных субпакетах `services/`
  (`rendering/`, `resolvers/`, `notifying/`), не сервисы. Сервис не
  зависит от сервиса — разделяемая логика выносится в такой объект
  (resolver/notifier/renderer), а не в peer-сервис
- `backend/app/domain` — доменные enum (`proposal_status.py`)
- `backend/app/schemas` — Pydantic DTO запросов/ответов
- `backend/app/infrastructure/telegram` — `TelegramSender`: тонкий httpx
  Bot API клиент (sendMessage); без токена — no-op, чтобы API работал
  без бота
- `backend/app/bots/telegram` — Telegram-бот уведомлений создателя
  (отдельный контейнер, `python -m app.bots.telegram.main`): `core/`
  (container/factory/context/menu/transport), `actions/commands` +
  `actions/callbacks/router`, тонкие `handlers/`, `keyboards/`,
  `parsing/`, `rendering/`, `guards/` (error boundary + логирование),
  `schemas/replies.BotReply`. Уведомления event-driven: их шлёт сам
  backend через `ProposalNotifier` в момент просмотра/ответа — бот
  обслуживает только входящие команды (подписка/список/отписка).
  План: `docs/TELEGRAM_BOT.md`
- `backend/migrations` — Alembic (async, asyncpg); `backend/main.py` —
  вход (uvicorn.run), `backend/app/app_factory.py` — сборка FastAPI +
  lifespan + exception handlers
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
  `CacheError` (Redis). Сервисы и endpoint'ы перехватывают их и рейзят
  конкретные `fastapi.HTTPException` (`status.HTTP_404_NOT_FOUND`,
  `409`, `403`, `415`, `413`, `502`…) с текстом в `detail` — доменных
  классов-исключений нет, catch-all в `app_factory.py` закрывает 500
  только для неожиданных.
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

## Правила проекта

- Никаких секретов в коде/логах; `.env` не коммитить, реальные значения не
  печатать в отчётах; `print()` в прикладном коде не используем.
- Не ослаблять `quality-gate.toml`, exclusions или thresholds ради зелёного
  результата.
- Не обновлять quality baseline без явного запроса пользователя.
- **Каждое новое замечание пользователя — правило в этот файл в том же
  ответе.** Не ждём напоминания: замечание про архитектуру/процесс сразу
  дописывается в соответствующий раздел.
- У оффера два читателя: партнёр (pitch, может ссылаться на механику) и
  клиент партнёра (купон — только понятная выгода, без жаргона механик).
  Тексты не смешиваем: `offer_text` для письма, `coupon_text` +
  `client_offer_examples` для купона.
- Миграции — только на изменения схемы (колонки, типы, constraint'ы).
  Data-only правки справочных данных (каталог, шаблоны) применяются на
  существующей БД прямыми `UPDATE`/пересидированием, без файла миграции.
- Русские шаблоны письма не требуют согласования падежей: подставляемые
  значения — в именительном падеже, фразу строим так, чтобы склонение
  не понадобилось («у меня {from_niche}», не «представляю {from_niche}»).
- Пресеты оффера живут на слоте связки (`fit_mechanics`), не на механике —
  общие формулировки протекают чужие продукты в пару (стоматология ≠
  десерты). Пресет — пара {offer, coupon}: один выбор заполняет оба поля.
- QR и share-ссылки обязаны открываться с телефона: loopback-база
  подменяется LAN-адресом (`LinkResolver`), `localhost` в payload —
  сканер отдаёт как текст и телефон её не откроет.
- Схема БД управляется только Alembic — `create_all()` при старте не
  вызывать.
- В файлах роутов — только endpoints. Локальный helper уходит в отдельный
  модуль или в сервис; файл не превращается в свалку всего подряд.
- Зеркальных пар `_x`/`x` для одного значения не создавать — у сущности
  один атрибут (урок: `Container._settings` + `Container.settings`).
- Инфра-исключения живут в `exceptions.py` своего пакета инфраструктуры
  (geo, storage, cache, persistence). Переиспользование в соседнем слое —
  не причина переноса в core.
- Runtime-настройка объявляется только когда реально подключена к
  потребителю (урок: `PUBLIC_BASE_URL` без override-правила — мёртвый
  параметр; `_public_base` в сервисе — его потребитель).
- Не возвращать неограниченные выборки из API и репозиториев —
  лимиты/пагинация явно.
- Celery-tasks синхронны снаружи: async use case запускается явным
  wrapper'ом; loop-bound ресурсы (sessions, клиенты) создаются и
  закрываются внутри одного запуска, не переиспользуются между event loops.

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


<!-- quality-gate:instructions:start -->
## Python code quality and quality gate workflow for Codex

Use the repo-scoped `$quality-gate-checks` skill when it is installed.

### Universal Python code quality rules

- Preserve unrelated user changes and stop to report a conflict before overwriting them.
- Read the repository instructions, README, architecture, and relevant module documentation before editing.
- Do not install dependencies, start services, or mutate external systems unless the task explicitly authorizes it.
- Write new text files as UTF-8 without a byte-order mark.
- Follow the existing project architecture and naming; place new files beside analogous ones.
- Do not introduce a layer, pattern, or abstraction without a concrete benefit for the current project.
- Explicitly type new and changed Python arguments, return values, class attributes, and public data structures.
- Name variables, attributes, and helpers for the entity and data they carry, not only their type: prefer `chunk_repository`, `flaky_session_maker`, `chunk_texts` over `repo`, `data`, `obj`, `tmp`, `flaky`.
- Document public contracts and non-trivial logic without comments or docstrings that merely restate the code.
- Prefer f-strings for string interpolation unless project compatibility or local style requires otherwise.
- Do not hide failures with a broad `except Exception` without re-raising, logging, or translating the error.
- Do not perform blocking I/O or CPU-heavy work directly in an async execution path.
- Do not add production fallback behavior solely to preserve obsolete test stubs, fakes, or mocks.
- Do not access another class's private or protected API except through inheritance or a documented necessity.
- Before removing a parameter, check Protocol, base-class, callback, fixture, and polymorphic-call contracts.
- Preserve public APIs, serialization, exception behavior, resource cleanup, and framework registration unless changed intentionally.
- Add or update tests for changed behavior; prioritize meaningful behavior and boundaries over line coverage.
- Reuse domain-named test fixtures and helpers instead of duplicating setup, mocks, and assertions.
- Update tests, schemas, and documentation together with observable contract changes.
- Link to the canonical documentation instead of duplicating long instructions across Markdown files.
- Run focused project tests first, then the broader suite required by repository policy and change risk.
- Report any incomplete task scope explicitly, including what remains, why, and the required follow-up.

### Performance rules

- Before changing an algorithm, estimate realistic input sizes such as documents, rows, time ranges, files, messages, and database records.
- Avoid repeated passes over large collections, repeated file reads, and repeated deserialization.
- Use streaming or partial processing instead of loading a large file or dataset in full when practical.
- Cache lookup tables and immutable data within one operation when this removes repeated I/O, queries, or computation.
- Avoid N+1 access patterns; when a database is used, queries should select only the data they need.
- For user-facing collections, use the project's shared pagination, explicit limits, and stable ordering.
- Keep expensive work bounded, including traversals, retries, payloads, and in-memory accumulation.

### Quality gate workflow

- When constants checking is enabled, inspect effective allowed settings locations and move confirmed CFG001 constants to a suitable approved file or package; candidates discovered by init are not automatically approved.
- For runtime settings, preserve defaults, wire the value to the actual consumer, and add ENV/template/documentation only when the parameter must be configurable. Do not make fixed protocol or financial constants configurable.
- Treat CFG002 advisory findings as candidates to investigate, not instructions to move every literal. Check module/class/self attributes, defaults and client calls; do not expand scope to excluded tests or scripts.
- Reviewers must verify settings placement, real consumer wiring, remaining duplicate literals, ENV requirements and import boundaries. Do not approve a merely declared but unused setting or hide findings through exclusions.
- Run `quality-gate config validate` before relying on project policy.
- Run `quality-gate doctor` when preparing the environment or diagnosing unavailable tools.
- Run `quality-gate changed --fix` after Python changes to apply Ruff safe fixes to the changed scope.
- Inspect the auto-fix diff, rerun focused tests, then run `quality-gate changed` without `--fix`.
- Run `quality-gate all` before completing substantial work.
- Use `quality-gate explain --json` to inspect effective paths, services, and enabled checks.
- Treat missing executables, timeouts, runtime errors, and malformed analyzer output as blocking failures.
- Do not weaken configuration, exclusions, suppressions, or thresholds merely to make a check pass.
- Do not update quality baselines unless the user explicitly requests and reviews that change.
- Report the commands run, blocking findings, and relevant report paths.
<!-- quality-gate:instructions:end -->
