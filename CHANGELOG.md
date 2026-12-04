# 📝 Changelog

Все значимые изменения Tournament Hub фиксируются в этом файле.

## [0.11.0] — интегрировано в main 2026-12-04

### Добавлено

- Снимки надёжности, SLO targets, error budget и burn rate.
- Историческая модель availability, redundancy coverage, failover readiness и health score.
- SLO Dashboard, API чтения и ручного снимка с аудитом.
- Redis-locked планировщик, retention и метрики Prometheus.
- Миграция `0010_slo_intelligence`, руководство и тесты.

### Изменено

- Версии Python/API и frontend синхронизированы на 0.11.0.
- Автоматический сбор снимков запускается в delivery worker.

[PR #17](https://github.com/Onmaynec/Tournament-Hub/pull/17) · [Руководство](docs/slo-intelligence.md). Отдельная публикация тега не заявляется.

## [0.10.0] - 2026-08-02

### Added

- 🔐 HMAC-SHA256 provider webhooks с timestamp replay window;
- 🧾 idempotent receipts по `(provider, event_id)`;
- 🧩 provider adapter SDK и registry extension modules;
- ✂️ отдельный clip-processing worker;
- 🔒 PostgreSQL `SKIP LOCKED`, leases и stale-job recovery;
- ♻️ exponential retry backoff и permanent failure после max attempts;
- 📡 provider-driven VOD sync, clip completion и broadcast health/failover;
- 📄 PDF и CSV exports production reports;
- 🖥️ Media Pipeline Console `/media.html?id=<MATCH_UUID>`;
- 📊 clip worker Prometheus metrics и Redis heartbeat;
- 🗃️ миграция `0009_provider_media_pipeline`;
- 📚 руководство `docs/provider-media-pipeline.md`;
- 🧪 unit-тесты signature verification, replay protection, redaction, adapters и exports.

### Changed

- версия API, Python package и frontend повышена до `0.10.0`;
- clip exports получили attempts, retry schedule, lease owner и adapter metadata;
- external providers завершают clip jobs только через signed webhook;
- custom provider может завершить clip синхронно безопасной query-window ссылкой;
- Docker Compose запускает отдельный `clip_worker` service.

### Security

- signature сравнивается через `hmac.compare_digest`;
- каждый provider использует отдельный environment secret;
- raw webhook payload, authorization headers и credentials не сохраняются;
- сохраняются только SHA-256 и allowlisted scalar fields;
- повторная доставка successful event не применяет mutation второй раз;
- provider event history и report exports требуют production-level access.

## [0.9.0] - 2026-08-02

### Added

- ⏱️ автоматический SLA scheduler внутри delivery worker;
- 🔒 Redis-lock для безопасной работы нескольких worker-инстансов;
- 📊 Prometheus-метрики SLA scan, opened и auto-resolved alerts;
- 📡 multi-destination broadcast с primary/standby topology;
- 🩺 health score, failure counter и ручной/автоматический failover;
- 🎬 provider-neutral VOD sync для Twitch, YouTube, Kick, VK и custom providers;
- ✂️ clip export jobs из replay markers с безопасным pre-roll/post-roll;
- 🎨 tournament-level branded overlay templates;
- 🖥️ отдельная Broadcast Reliability Console `/reliability.html?id=<MATCH_UUID>`;
- 📋 версионируемый post-match production report с grade A–F;
- 🗃️ миграция `0008_broadcast_reliability`;
- 📚 руководство `docs/broadcast-reliability.md`;
- 🧪 unit-тесты scheduler, failover, clip window и report grading.

### Changed

- версия API, Python-пакета и frontend повышена до `0.9.0`;
- активное failover-направление синхронизируется с legacy `MatchBroadcast`;
- overlay поддерживает safe design tokens, logo и layouts `scorebar`, `compact`, `lower_third`;
- delivery worker теперь одновременно обслуживает notification outbox и SLA scheduler;
- README и roadmap обновлены под broadcast reliability lifecycle.

### Security

- observer остаётся read-only, write-actions доступны только назначенному production crew;
- provider credentials не сохраняются в VOD assets;
- stream, VOD, clip и logo URLs проходят protocol validation;
- overlay не принимает произвольный CSS или внутренние production metadata;
- failover, VOD, clip, template binding и report generation записываются в audit log;
- публичный branded overlay возвращает только безопасную read model.

## [0.8.0] - 2026-08-02

### Added

- 🎬 Live Production Suite с отдельной web-панелью;
- 👥 multi-referee crew: lead referee, assistant, observer и producer;
- 🔁 атомарный lead-referee handoff с историей смен;
- 🎞️ replay/VOD markers по активному live clock;
- 🚨 SLA alerts для check-in, задержки старта, длинных пауз и offline broadcast;
- 📈 автоматическая escalation severity и idempotent повторный SLA scan;
- ⚡ публичный match-specific WebSocket;
- 🖼️ read-only broadcast overlay для OBS и vMix;
- 🎨 overlay themes: transparent, dark и light;
- 🌐 публичные replay markers и overlay endpoints;
- 🗃️ миграция `0007_live_production`;
- 📚 документация и готовые API-примеры;
- 🧪 unit-тесты SLA и VOD-таймкодов.

### Changed

- версия API, Python-пакета и frontend повышена до `0.8.0`;
- Public Match Center перешёл с 15-секундного polling на WebSocket с fallback reload;
- все существующие match events автоматически fan-out в публичный match channel;
- handoff сохраняет совместимость с v0.7 через обновление primary referee assignment;
- active replay offset исключает завершённые и текущие паузы.

### Security

- crew назначает только `owner` или `organizer`;
- observer имеет только read-only доступ;
- handoff выполняет только текущий lead referee или организатор;
- private replay markers не попадают в public APIs;
- overlay скрывает crew notes, SLA details, audit data и UUID авторов;
- marker offset проверяется относительно серверного live clock.

## [0.7.0] - 2026-08-02

### Added

- ⚖️ назначение судьи на конкретный матч;
- 🔴 live-session со строгими переходами start / pause / resume / end;
- ⏱️ активный таймер матча без учёта пауз;
- 📜 referee timeline для notes, warnings, penalties и technical issues;
- 📡 broadcast metadata: platform, URL, язык, кастеры, статус и featured flag;
- 🖥️ standalone Referee Console `/referee.html?id=<MATCH_UUID>`;
- 🌐 публичный Live Match Center `/match.html?id=<MATCH_UUID>`;
- 🔄 автоматическое обновление публичной страницы каждые 15 секунд;
- 📊 live analytics: длительность, паузы, no-show, переносы, incidents и broadcasts;
- 🗃️ миграция `0006_referee_broadcast`;
- 📚 руководство `docs/referee-broadcast.md`;
- 🧪 unit-тесты live state machine и duration analytics.

### Changed

- версия API, Python-пакета и frontend повышена до `0.7.0`;
- broadcast автоматически переходит в `live` и `ended` вместе с live-session;
- публичный match endpoint возвращает команды, карты, veto, broadcast и безопасный timeline;
- WebSocket и audit log получают live, referee, broadcast и timeline события.

### Security

- судьёй матча может быть только пользователь с ролью `judge`, `organizer` или `owner`;
- `judge` управляет только назначенным ему матчем;
- lifecycle events нельзя подделать через ручной timeline endpoint;
- публичный endpoint не раскрывает `event_data` и идентификатор автора incident;
- stream URL принимается только с протоколом HTTP или HTTPS.

## [0.6.0] - 2026-08-02

### Added

- 🖥️ полноценная Organizer Console вместо статического dashboard;
- ⚡ агрегированный operations endpoint для турнирной панели;
- 🚨 серверная очередь приоритетов: dispute, перенос, check-in, расписание и veto;
- 🎮 интерактивные карточки всех матчей с названиями и тегами команд;
- 🗓️ календарный экран, изменение времени и экспорт `.ics`;
- ✅ ручной check-in команд из drawer матча;
- 🗺️ web-редактор map pool и пошаговый map veto;
- 🎯 покарточный ввод результатов BO1 / BO3 / BO5;
- 🔄 одобрение и отклонение запросов переноса;
- ⚠️ фиксация технического результата из web-панели;
- 🔐 session-aware UI поверх Discord OAuth2;
- 📚 руководство `docs/organizer-console.md`;
- 🧪 unit-тесты operational priorities и KPI.

### Changed

- версия API, Python-пакета и frontend повышена до `0.6.0`;
- главная страница стала рабочим центром организатора;
- frontend после каждой операции обновляет operations snapshot, veto и карты;
- public tournament page сохранена отдельным read-only режимом;
- operations API возвращает человекочитаемые команды, map/veto counters и pending reschedule.

### Security

- operations snapshot доступен только `owner` и `organizer`;
- write-actions продолжают проходить серверный RBAC независимо от состояния UI;
- Discord access/refresh tokens не читаются frontend-кодом и остаются в HttpOnly cookies.

## [0.5.0] - 2026-08-01

### Added

- 🧩 форматы серий BO1, BO3 и BO5 на уровне турнира и матча;
- 🗺️ настраиваемый map pool с нормализацией и защитой от дубликатов;
- 🚫 пошаговый map veto с pick, ban и автоматическим decider;
- 🎯 отдельные карты серии и покарточная фиксация результата;
- 🗓️ расписание матчей, окно check-in и grace period;
- 🔄 запросы переноса с решением организатора;
- ⚠️ технические результаты без изменения ELO;
- 🔁 матчевые замены основного игрока на зарегистрированного запасного;
- 📅 экспорт расписания турнира в `.ics`;
- 🗃️ миграция `0005_match_operations`;
- 📚 руководство `docs/match-operations.md`;
- 🧪 тесты серий, veto, check-in и iCalendar.

### Changed

- версия API, Python-пакета и frontend повышена до `0.5.0`;
- формат серии турнира копируется в матчи при генерации сетки;
- BO3 и BO5 завершаются только через покарточные результаты;
- завершение серии автоматически обновляет сетку, рейтинг, уведомления и Discord room;
- расписание и переносы сбрасывают check-in обеих команд.

### Security

- veto и check-in проверяют очередь и полномочия капитана или заместителя;
- технические результаты доступны только организаторам;
- замена разрешает вход только зарегистрированному substitute той же команды;
- все критичные match operations записываются в audit log.

## [0.4.0] - 2026-08-01

### Added

- 🎮 автоматическое создание приватных Discord match-room каналов;
- 🗂️ режимы завершения комнаты: archive, delete и keep;
- 🎖️ синхронизация ролей участника, судьи, финалиста и чемпиона;
- 🔄 Redis-очередь Discord automation с идемпотентным повторным запуском;
- 🔐 Discord OAuth2 Authorization Code flow с одноразовым `state`;
- 🍪 HttpOnly access/refresh cookies и ротация refresh-сессий;
- 📨 notification outbox для Telegram, Discord и email;
- ♻️ exponential backoff, ручной retry и dead-letter статус;
- 🧙 Telegram FSM и Discord Modal/Select мастера создания команд и турниров;
- 🗃️ миграция `0004_discord_automation`;
- 📚 документация Discord Automation, OAuth2 и delivery worker;
- 🧪 37 unit-тестов, включая OAuth, delivery, Discord naming и FSM.

### Changed

- версия API, Python-пакета и web-панели повышена до `0.4.0`;
- worker теперь обрабатывает очередь доставки и сохраняет heartbeat;
- генерация сетки автоматически ставит Discord room/role задачи в очередь;
- завершение матча ставит задачу архивирования комнаты;
- приглашения, результаты и споры создают outbox-события.

### Security

- Discord access token не сохраняется после получения профиля;
- OAuth tokens не помещаются в URL или localStorage;
- bot integrations защищены отдельным `BOT_SERVICE_TOKEN`;
- delivery logs не содержат bot/email credentials.

## [0.3.0] - 2026-08-01

### Added

- 🔗 одноразовые коды привязки Telegram и Discord с TTL 10 минут;
- 👤 единый список `UserIdentity`;
- 🤖 Telegram и Discord команды профиля, linking и unlinking;
- 👥 приглашения в команды с токеном и сроком действия;
- 🎖️ роли капитана, заместителя, игрока и запасного;
- 🔒 roster lock и отдельные лимиты состава;
- 🔔 пользовательские настройки уведомлений;
- 📜 audit log для identity и team operations;
- 🗃️ миграция `0003_identity_and_teams`;
- 🧪 тесты linking и roster policy — всего 24 теста.

### Fixed

- сортировка импортов и unused variable, найденные Ruff в CI v0.2;
- удалённый TypeScript `moduleResolution=node10`;
- frontend Docker теперь использует корректный SPA Nginx config;
- сервис кодов поддерживает Redis `GETDEL` и fallback-хранилище для разработки.

### Changed

- версия API, Python-пакета и frontend повышена до `0.3.0`;
- создание команды автоматически добавляет капитана в ростер;
- команды ботов используют отдельный `BOT_SERVICE_TOKEN`.

## [0.2.0] - 2026-08-01

### Added

- 🥇 генератор Double Elimination;
- 🔻 верхняя и нижняя сетка;
- 🏆 Grand Final и условный Reset Final;
- 🔄 переход победителя и проигравшего между узлами;
- 🕊️ каскадное разрешение BYE и пустых нижних узлов;
- 🔁 Round Robin schedule;
- 📊 standings с тай-брейками;
- 🤝 ничьи в Round Robin;
- 🗓️ сезоны и сезонный leaderboard;
- 📜 история изменений ELO;
- 📦 CSV, JSON и XLSX export;
- 🌐 публичный endpoint по slug;
- 🧩 визуальная сетка с масштабированием;
- 🤖 Telegram `/bracket` и `/standings`;
- 🎮 Discord `/tournament_bracket` и `/tournament_standings`;
- 🗃️ миграция `0002_competition_formats`;
- 🧪 дополнительные unit-тесты — всего 16.

### Changed

- версия API и пакета повышена до `0.2.0`;
- единый `BracketGenerator` выбирает стратегию формата;
- результат Round Robin может завершиться ничьёй;
- рейтинг сохраняет историю для обеих команд;
- README и документы полностью обновлены под v0.2.

## [0.1.0] - 2026-08-01

### Added

- FastAPI API и WebSocket gateway;
- SQLAlchemy-модели основных сущностей;
- Single Elimination с BYE;
- сервис ELO;
- Telegram- и Discord-боты;
- React/Vite web dashboard;
- Docker Compose, Nginx и GitHub Actions;
- русскоязычная документация и тесты.
