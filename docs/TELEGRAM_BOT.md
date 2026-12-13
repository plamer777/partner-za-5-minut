# Telegram-бот: уведомления для создателя предложения

План реализации. За образец архитектуры и оформления взят бот из
DeribitDataservice (`app/bots/telegram`): тонкие handlers → actions →
рендереры, transport-neutral `BotReply`, callback-router, guards —
та же структура каталогов, другой домен.

## Сценарии

1. Создатель сгенерировал карточку → на странице видит блок
   «Telegram-уведомления»: кнопку «Подписаться в Telegram» и код
   в рамке для ручной подписки.
2. Кнопка — deep link `https://t.me/<bot>?start=trk_<code>`:
   Telegram открывает бота, `/start` приходит с payload'ом — бот
   привязывает чат к предложению **без ввода**. Fallback для тех, кто
   зашёл в бота напрямую: `/track <код>` или просто код сообщением.
3. Подписка активна → уведомления приходят **сами, в момент события**:
   новый просмотр (не автора), ответ партнёра (принял/отклонил).
4. `/list` — все отслеживаемые предложения со статусом и счётчиком
   просмотров; inline-кнопки: «Статус», «Открыть в браузере»
   (url-кнопка на share-ссылку), «Отписаться».
5. Несколько предложений на один чат — подписки независимы, бот
   становится «ящиком входящих» по всем карточкам пользователя.

## Подписка по deep link — как работает

`?start=<payload>` доезжает в `message.text` вида `/start trk_4F9K2Q8Z`.
Хендлер разбирает payload → `TrackingService.subscribe(chat_id, code)`.

Код — новое поле `proposals.track_code`: короткий уникальный
(`secrets.token_urlsafe(6)`, ~8 символов, unique index). Это
**отдельный секрет уровня «чтение»**: по коду можно подписаться и
смотреть статистику, но нельзя править карточку — в отличие от
`manage_key`. Один и тот же код используется и в deep link, и при
ручном вводе — одна сущность, два входа.

Видимость кода: **только создателю** — в ответе `create()` (как
`manage_key`) и в `GET /proposals/{id}?creator_key=…` при валидном
ключе. В публичный `ProposalOut` не попадает — партнёр по share-ссылке
его не видит, иначе любой зритель подписался бы на чужие уведомления.

## Push — event-driven, без цикла опроса

`sendMessage` — обычный POST в Bot API: отправить уведомление может
**любой процесс с токеном**, не только контейнер бота. События
(просмотр, ответ) происходят внутри API — значит уведомление шлёт сам
backend в тот же момент:

- `ProposalService.get_and_register_view` — когда просмотр реально
  засчитан (не создатель, не повтор) → `notifier.notify_view(proposal)`
- `ProposalService.respond` — партнёр ответил →
  `notifier.notify_response(proposal, action)`

`ProposalNotifier` (`services/notifying/`) — дочерний объект уровня
`LinkResolver`: достаёт `chat_id` подписчиков из
`telegram_subscriptions` и отправляет текст через `TelegramSender`.
Сервис не зависит от сервиса — отправка живёт в dependency-объекте.
Ошибки Telegram внутри `notify_*` гасятся и логируются —
уведомление никогда не роняет основной запрос.

Никакого цикла, очереди и watermark'ов: событие → одна отправка.
`telegram_subscriptions` хранит только связку:

`id`, `proposal_id` FK, `chat_id`, `created_at` +
`UNIQUE(proposal_id, chat_id)` — повторная подписка идемпотентна
(`INSERT ... ON CONFLICT DO NOTHING`, гонка решается в БД).

## Архитектура

Бот — presentation layer поверх `TrackingService`, без SQL и HTTP:
контейнер бота ходит в ту же PostgreSQL напрямую (как в Deribit —
бот использует только use case). Отдельный контейнер, тот же image,
другой `command:`.

```
backend/app/bots/telegram/
  main.py                  — entrypoint: logging, bounded retries,
                             infinity_polling
  core/
    bot_factory.py         — create_bot: actions + register handlers
    container.py           — BotContainer: engine + telegram sender +
                             tracking_scope() (session → TrackingService)
    context.py             — зависимости handlers (scope factory, links)
    menu.py                — set_my_commands + MenuButtonCommands
    transport.py           — send_reply (BotReply → HTML + keyboard)
  actions/
    commands/{navigation,track,tracking,untrack}.py
    callbacks/router.py    — диспетчер "trk:<action>:<id>"
    errors.py              — ErrorResponder (safe user-facing text)
  handlers/{start,track,callbacks,fallback}.py   — только register()
  keyboards/tracking.py    — inline-кнопки подписок, url-кнопка «открыть»
  parsing/{commands,callbacks}.py
  rendering/{status,tracking,errors}.py          — HTML-тексты
  schemas/replies.py       — BotReply(text, keyboard)
  guards/{errors,observability}.py               — guard_message/_callback,
                                                   log_message/_callback
  exceptions/errors.py     — BotConfigurationError, BotUsageError,
                             StaleCallbackError
```

### Слой приложения (backend)

- `app/services/tracking_service.py` — bot-facing use case:
  `subscribe(chat_id, code)`, `list_tracked(chat_id)`,
  `status(chat_id, code)`, `unsubscribe(chat_id, code)` — вызывается
  только контейнером бота
- `app/services/notifying/proposal_notifier.py` — `ProposalNotifier`:
  `notify_view(proposal)`, `notify_response(proposal, action)` —
  guarded (`except Exception` + log); инжектируется в
  `ProposalService` как обычная зависимость
- `app/infrastructure/telegram/sender.py` — `TelegramSender`: тонкий
  httpx-клиент `sendMessage`, зеркало `OsmClient`/`MinioStorage`
- `app/infrastructure/persistence/models/telegram_subscription.py` +
  `repositories/tracking_repo.py` — модель и SQL
- `proposals.track_code` — колонка + unique index + backfill
  (миграция — структурное изменение)
- `LinkResolver.bot_link(code)` — рядом с `url()`/`base()`:
  `https://t.me/<TELEGRAM_BOT_USERNAME>?start=trk_<code>`

### Wiring

- `Container`: `self.telegram_sender = TelegramSender(settings)`;
  `proposal_service()` добавляет `TrackingService(TrackingRepository(
  session), self.telegram_sender)` и отдаёт его в `ProposalService`.
- Лимит аргументов PLR0913 (≤5): репозитории сворачиваются в
  `ProposalRepos(catalog, proposal)` — `repositories/proposal_repos.py`,
  тот же прецедент, что `ProposalRenderers`. Итого: `config`, `repos`,
  `renderers`, `storage`, `tracking` — 5.
- `BotContainer`: собственный engine/session-factory; `tracking_scope()`
  — async ctx manager: открывает сессию, собирает repo+service,
  закрывает на выходе. Handlers работают через
  `async with ctx.tracking() as svc:` — конструирование только в
  composition root.
- `BotContext` также держит `links: LinkResolver` для url-кнопки
  «Открыть в браузере»: `links.url(proposal.id, api_base)` — резолвер
  уже решает public/LAN подстановку (`request_base` =
  `PUBLIC_BASE_URL` или `http://localhost` → LAN-IP).

## Функционал бота

| Команда | Действие |
|---|---|
| `/start` / `/start trk_<code>` | приветствие / подписка по deep link |
| `/track <код>` | подписаться по коду |
| `<код>` (текстом) | то же — fallback-хендлер распознаёт код |
| `/list` | мои подписки + кнопки: статус / открыть / отписаться |
| `/untrack <код>` | отписаться |
| `/help` | справка |

Callback-протокол: `trk:status:<proposal_id>`, `trk:del:<proposal_id>`;
кнопка «Открыть в браузере» — обычная `url=` кнопка с `share_url`.
Stale/неизвестный callback → `StaleCallbackError` →
«Ошибка. Попробуйте ещё раз».

Тексты уведомлений:

- «👁 Новый просмотр карточки „{from_niche} → {to_niche}“ · всего N»
- «✅ Партнёр ответил по „{title}“: принял» / «отклонил»

## Изменения API и фронта

- `POST /proposals` (create): в ответе `track_code` + `bot_url`
  (рядом с `manage_key`).
- `GET /proposals/{id}?creator_key=…`: те же поля при валидном ключе —
  фронт показывает блок Telegram при повторном заходе.
- `ProposalOut`: `track_code`/`bot_url`, заполняемые только для
  создателя (как `manage_key`).
- Фронт (`app.js`/css): блок «Telegram-уведомления» на странице
  карточки, виден только при наличии `pf_creator_<id>` — кнопка
  deep link + код в `<code>`-рамке + «Скопировать».

## Настройки (`app/core/settings.py`)

`TELEGRAM_BOT_TOKEN: SecretStr | None`, `TELEGRAM_BOT_USERNAME`,
`TELEGRAM_POLLING_TIMEOUT_SECONDS=30`, `TELEGRAM_STARTUP_ATTEMPTS=3`,
`TELEGRAM_STARTUP_RETRY_DELAY_SECONDS=5.0`. Без токена бот логирует и
завершается кодом 2; `TelegramSender` без токена — no-op (уведомления
тихо пропускаются) — API не завязан на бота.

## Инфраструктура

- `pyproject.toml`: `pytelegrambotapi>=4.37.1` (версия из Deribit).
- `docker-compose.yaml`: сервис `bot` — тот же build,
  `command: python -m app.bots.telegram.main`, `profiles: ["telegram"]`,
  `depends_on: db(healthy) + migrate(completed)`, `restart: unless-stopped`.
- Миграция: `telegram_subscriptions` + `proposals.track_code`.
- Локально без Docker: `cd backend && uv run python -m app.bots.telegram.main`.

## Тесты (`backend/tests/bots/telegram/`)

Зеркалим app: `helpers/` (builders, doubles — fake message/call
объекты), `test_actions` (subscribe/list/untrack → `BotReply`),
`test_callbacks` (router: status/del, stale data), `test_renderers`
(HTML-тексты), `test_bot_factory`/`test_handler_registration`,
`test_notify` (notify_*: подписчикам ушло, без подписчиков — тишина,
ошибка sender'а проглочена).
Интеграция `TrackingService` — на testcontainers Postgres:
подписка по коду, неверный код → отказ, идемпотентный re-subscribe,
unsubscribe, `notify_view` шлёт только подписанным чатам.

## Порядок работ

1. Миграция + модель `telegram_subscriptions`, `track_code` + backfill
2. `TelegramSender` + `TrackingService` + `TrackingRepository` +
   интеграционные тесты; `ProposalRepos` bundle; notify-вызовы в
   `ProposalService`
3. Скелет бота: container/bot_factory/main/menu + навигация
4. Actions: track (deep link + ручной код), list/status, untrack;
   callbacks-router; клавиатуры; рендереры
5. API: `track_code`/`bot_url` создателю; фронт-блок Telegram
6. Compose-сервис, настройки, прогон gate, живой смоук с тестовым ботом
