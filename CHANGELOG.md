# 📝 Changelog

Все значимые изменения Tournament Hub фиксируются в этом файле.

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
