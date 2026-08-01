# 📝 Changelog

Все значимые изменения Tournament Hub фиксируются в этом файле.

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
