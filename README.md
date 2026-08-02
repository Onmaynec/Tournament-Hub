<div align="center">

# 🏆 Tournament Hub

### Турниры в Telegram, Discord и Web — от регистрации до live-трансляции

[![Version](https://img.shields.io/badge/version-0.7.0-a78bfa)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-22c55e.svg)](LICENSE)

**FastAPI · React · PostgreSQL · Redis · Telegram · Discord · WebSocket**

> 🚫 Без нейросетей, машинного обучения и внешних AI-сервисов.

</div>

---

## 🌟 Что нового в v0.7

- ⚖️ назначение судьи на матч;
- 🔴 live state machine: `start → pause → resume → end`;
- ⏱️ активное время без учёта пауз;
- 📜 timeline: notes, warnings, penalties и technical issues;
- 📡 Twitch / YouTube / Kick / VK / custom broadcast metadata;
- 🖥️ отдельная Referee Console;
- 🌐 публичный Live Match Center;
- 📊 аналитика длительности, пауз, no-show, переносов и incidents;
- 🗃️ миграция `0006_referee_broadcast`.

Документация: [docs/referee-broadcast.md](docs/referee-broadcast.md).

## ✨ Возможности

### 🏟️ Турниры

- Single Elimination с BYE;
- Double Elimination с Winners/Losers Bracket, Grand Final и Reset Final;
- Round Robin со standings и тай-брейками;
- воспроизводимый посев, регистрации и check-in;
- публичные страницы по slug;
- CSV, JSON, XLSX и `.ics` export.

### ⚔️ Match Operations

- BO1 / BO3 / BO5;
- map pool, pick / ban / automatic decider;
- покарточные результаты и автоматическое завершение серии;
- расписание и окно match check-in;
- переносы с решением организатора;
- технический результат без изменения ELO;
- замены на зарегистрированного substitute;
- автоматическое продвижение по сетке.

### ⚖️ Referee & Broadcast Center

- судья назначается организатором на конкретный матч;
- `judge` не может управлять чужими матчами;
- live lifecycle защищён серверным state machine;
- active duration исключает завершённые и текущие паузы;
- incidents попадают в audit log, WebSocket и публичный timeline;
- broadcast автоматически становится `live` при старте и `ended` при завершении;
- public endpoint не раскрывает внутренний `event_data`.

Web-страницы:

```text
/referee.html?id=<MATCH_UUID>  # судейская консоль
/match.html?id=<MATCH_UUID>    # публичный live match
```

### 🖥️ Organizer Console

- KPI турнира и очередь матчей, требующих внимания;
- web-редактор map pool;
- расписание, check-in, veto и ввод результатов;
- одобрение переносов и технические исходы;
- Discord OAuth2 session в HttpOnly cookies;
- адаптивная тёмная панель.

### 👥 Аккаунты и команды

- единый Telegram ↔ Discord ↔ email профиль;
- одноразовые linking codes через Redis `GETDEL`;
- капитан, заместитель, игрок и запасной;
- приглашения с TTL и roster lock;
- audit log и пользовательские notification preferences.

### 🎮 Discord Automation и Delivery

- приватные match-room и роли турнира;
- lifecycle `archive`, `delete` или `keep`;
- PostgreSQL outbox + Redis queue;
- Telegram, Discord DM и SMTP adapters;
- idempotency key, exponential backoff и dead-letter;
- Telegram FSM и Discord Modal/Select мастера.

## 🧱 Архитектура

```mermaid
flowchart LR
    TG[Telegram Bot] --> API[FastAPI /api/v1]
    DC[Discord Bot] --> API
    WEB[Organizer Console] --> API
    REF[Referee Console] --> API
    PUB[Public Pages] --> API
    WEB <--> WS[WebSocket Gateway]
    REF <--> WS

    API --> APP[Application Services]
    APP --> DB[(PostgreSQL)]
    API --> REDIS[(Redis)]
    REDIS --> DELIVERY[Delivery Worker]
    REDIS --> AUTOMATION[Discord Automation]
```

Слои:

- `domain` — enums, exceptions и чистые правила;
- `application` — сетки, ELO, state machines, analytics и delivery;
- `infrastructure` — SQLAlchemy, PostgreSQL, Redis, JWT и adapters;
- `presentation` — REST, WebSocket и Pydantic schemas;
- `apps` — API, worker, боты и Vite frontend.

## 🚀 Быстрый запуск

```bash
git clone https://github.com/Onmaynec/Tournament-Hub.git
cd Tournament-Hub
cp .env.example .env
```

Минимальные секреты:

```dotenv
APP_SECRET_KEY=replace-with-a-long-random-secret
BOT_SERVICE_TOKEN=replace-with-a-long-service-secret
TELEGRAM_BOT_TOKEN=
DISCORD_BOT_TOKEN=
DISCORD_CLIENT_ID=
DISCORD_CLIENT_SECRET=
```

Запуск:

```bash
docker compose up --build
# с ботами:
docker compose --profile bots up --build
```

После запуска:

- Organizer Console: `http://localhost`;
- Swagger: `http://localhost/api/docs`;
- health: `http://localhost/health`;
- readiness: `http://localhost/ready`;
- metrics: `http://localhost/metrics`.

## 🧑‍💻 Разработка

```bash
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
python scripts/seed.py
uvicorn apps.api.main:app --reload
```

Frontend:

```bash
cd apps/frontend
npm install
npm run dev
```

## 🔌 Основные API

### Tournament Operations

```text
GET    /api/v1/tournaments
POST   /api/v1/tournaments
POST   /api/v1/tournaments/{id}/generate-bracket
GET    /api/v1/tournaments/{id}/operations
GET    /api/v1/tournaments/{id}/bracket
GET    /api/v1/tournaments/{id}/standings
GET    /api/v1/tournaments/{id}/calendar.ics
GET    /api/v1/tournaments/{id}/live-analytics
```

### Match Operations

```text
PUT    /api/v1/matches/{id}/schedule
POST   /api/v1/matches/{id}/check-in
GET    /api/v1/matches/{id}/veto
POST   /api/v1/matches/{id}/veto
GET    /api/v1/matches/{id}/maps
POST   /api/v1/matches/{id}/maps/{number}/result
POST   /api/v1/matches/{id}/reschedule-requests
POST   /api/v1/matches/{id}/technical-result
POST   /api/v1/matches/{id}/substitutions
```

### Referee & Broadcast

```text
PUT    /api/v1/matches/{id}/referee
GET    /api/v1/matches/{id}/live-console
POST   /api/v1/matches/{id}/live/start
POST   /api/v1/matches/{id}/live/pause
POST   /api/v1/matches/{id}/live/resume
POST   /api/v1/matches/{id}/live/end
POST   /api/v1/matches/{id}/timeline
PUT    /api/v1/matches/{id}/broadcast
GET    /api/v1/public/matches/{id}
```

## 🗃️ Миграции

```text
0001_initial
0002_competition_formats
0003_identity_and_teams
0004_discord_automation
0005_match_operations
0006_referee_broadcast
```

```bash
alembic upgrade head
alembic current
alembic downgrade -1
```

## 🧪 Проверки

```bash
python -m compileall -q src apps tests scripts migrations
ruff check .
mypy src apps
alembic upgrade head
pytest --cov=tournament_hub

cd apps/frontend
npm install
npm run build
```

CI также собирает backend и frontend Docker images.

## 🛡️ Безопасность

- JWT, RBAC и assignment-level authorization;
- Discord OAuth2 `state`, redirect allowlist и refresh rotation;
- HttpOnly Secure SameSite cookies;
- ORM и Pydantic validation;
- bot integrations защищены отдельным service token;
- lifecycle и critical actions фиксируются в audit log;
- секреты не записываются в логи;
- public APIs возвращают только безопасные read models.

Подробнее: [SECURITY.md](SECURITY.md).

## 🗺️ Roadmap

### Готово

- [x] Single / Double Elimination и Round Robin;
- [x] ELO, сезоны, exports и public tournament pages;
- [x] identity linking, команды и roster lock;
- [x] Discord automation и delivery worker;
- [x] BO1 / BO3 / BO5, map pool, veto и match operations;
- [x] Organizer Console;
- [x] Referee Console, broadcast metadata и public live match;
- [x] duration, no-show, reschedule и incident analytics.

### Следующая версия

- multi-referee crew и handoff;
- VOD / replay markers;
- мгновенные public WebSocket updates;
- live SLA alerts и escalation;
- broadcast overlays и read-only embed mode.

## 📚 Документация

- [Архитектура](docs/architecture.md)
- [Match Operations](docs/match-operations.md)
- [Organizer Console](docs/organizer-console.md)
- [Referee & Broadcast Center](docs/referee-broadcast.md)
- [Аккаунты и команды](docs/identity-and-teams.md)
- [Discord Automation](docs/discord-automation.md)
- [Delivery Worker](docs/notifications.md)
- [Развёртывание](docs/deployment.md)
- [Безопасность](SECURITY.md)

## 📄 Лицензия

Проект распространяется по лицензии [MIT](LICENSE).
