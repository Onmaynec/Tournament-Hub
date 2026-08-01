# 📝 Changelog

Все значимые изменения Tournament Hub фиксируются в этом файле.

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
