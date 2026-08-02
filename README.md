<div align="center">

# 🏆 Tournament Hub

### Турниры в Telegram, Discord и Web — от регистрации до live-production

[![Version](https://img.shields.io/badge/version-0.8.0-22d3ee)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-22c55e.svg)](LICENSE)

**FastAPI · React · PostgreSQL · Redis · Telegram · Discord · WebSocket**

> 🚫 Без нейросетей, машинного обучения и внешних AI-сервисов.

</div>

---

## 🌟 Что нового в v0.8

- 👥 multi-referee production crew;
- 🔁 lead-referee handoff с полной историей;
- 🎞️ replay и VOD markers по активному таймеру;
- 🚨 live SLA alerts и автоматическая escalation;
- ⚡ мгновенные public WebSocket updates;
- 🖼️ browser-source overlay для OBS и vMix;
- 🎨 transparent, dark и light overlay themes;
- 🖥️ отдельная Live Production Console;
- 🗃️ миграция `0007_live_production`.

Документация: [docs/live-production.md](docs/live-production.md).

## ✨ Возможности

### 🏟️ Турниры и сетки

- Single Elimination с BYE;
- Double Elimination с Winners/Losers Bracket, Grand Final и Reset Final;
- Round Robin со standings и тай-брейками;
- воспроизводимый посев, регистрации и tournament check-in;
- сезоны, ELO и история рейтинга;
- CSV, JSON, XLSX и `.ics` export;
- публичные страницы по slug.

### ⚔️ Match Operations

- BO1 / BO3 / BO5;
- map pool, pick / ban / automatic decider;
- покарточные результаты и автоматическое завершение серии;
- расписание и match check-in;
- переносы с решением организатора;
- технический результат без изменения ELO;
- замены на зарегистрированного substitute;
- автоматическое продвижение по сетке.

### 🖥️ Organizer Console

- KPI турнира и очередь матчей, требующих внимания;
- web-редактор map pool;
- расписание, check-in, veto и ввод результатов;
- одобрение переносов и технические исходы;
- Discord OAuth2 session в HttpOnly cookies;
- адаптивная тёмная панель.

### ⚖️ Referee & Broadcast Center

- назначение lead referee на конкретный матч;
- live lifecycle `start → pause → resume → end`;
- активное время без учёта пауз;
- warnings, penalties и technical incidents;
- Twitch, YouTube, Kick, VK и custom broadcast metadata;
- автоматическая синхронизация broadcast с live lifecycle;
- публичный безопасный match timeline.

### 🎬 Live Production Suite

Crew roles:

- `lead_referee` — lifecycle, incidents и handoff;
- `assistant_referee` — markers и production actions;
- `observer` — read-only production console;
- `producer` — broadcast, markers и overlay.

Production-возможности:

- атомарная смена lead referee без остановки матча;
- история смен с audit и timeline events;
- replay markers с типом, картой, таймкодом и public/private режимом;
- marker offset считается по серверному live clock;
- SLA для check-in, задержки старта, длинной паузы и offline stream;
- severity повышается при превышении порога в 2 и 4 раза;
- повторный scan обновляет alert без дубликатов;
- исчезнувшие нарушения автоматически закрываются;
- публичный WebSocket получает все match и production events;
- overlay доступен по match UUID и стабильному slug.

### 👥 Аккаунты и команды

- единый Telegram ↔ Discord ↔ email профиль;
- одноразовые linking codes через Redis `GETDEL`;
- капитан, заместитель, игрок и запасной;
- приглашения с TTL и roster lock;
- audit log и notification preferences.

### 🎮 Discord Automation и Delivery

- приватные match-room и роли турнира;
- lifecycle `archive`, `delete` или `keep`;
- PostgreSQL outbox + Redis queue;
- Telegram, Discord DM и SMTP adapters;
- idempotency key, exponential backoff и dead-letter;
- Telegram FSM и Discord Modal/Select мастера.

## 🌐 Web-страницы

```text
/                                  # Organizer Console
/referee.html?id=<MATCH_UUID>       # Referee Console
/production.html?id=<MATCH_UUID>    # Live Production Suite
/match.html?id=<MATCH_UUID>         # Public Match Center
/overlay.html?slug=<OVERLAY_SLUG>   # OBS/vMix browser source
```

Public Match Center использует WebSocket и автоматически переключается на fallback reload при потере соединения.

## 🧱 Архитектура

```mermaid
flowchart LR
    TG[Telegram Bot] --> API[FastAPI /api/v1]
    DC[Discord Bot] --> API
    ORG[Organizer Console] --> API
    REF[Referee Console] --> API
    PROD[Production Console] --> API
    PUBLIC[Public Match] <--> MWS[Match WebSocket]
    OVERLAY[Broadcast Overlay] <--> MWS

    API --> APP[Application Services]
    APP --> DB[(PostgreSQL)]
    API --> REDIS[(Redis)]
    REDIS --> DELIVERY[Delivery Worker]
    REDIS --> AUTOMATION[Discord Automation]
```

Слои:

- `domain` — enums, exceptions и чистые правила;
- `application` — сетки, ELO, state machines, SLA и marker rules;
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
GET    /api/v1/tournaments/{id}/sla-alerts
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

### Live Production

```text
GET    /api/v1/matches/{id}/production-console
PUT    /api/v1/matches/{id}/crew/{user_id}
DELETE /api/v1/matches/{id}/crew/{user_id}
POST   /api/v1/matches/{id}/crew/handoff
GET    /api/v1/matches/{id}/replay-markers
POST   /api/v1/matches/{id}/replay-markers
POST   /api/v1/matches/{id}/sla/scan
POST   /api/v1/sla-alerts/{id}/acknowledge
POST   /api/v1/sla-alerts/{id}/resolve
PUT    /api/v1/matches/{id}/overlay
GET    /api/v1/public/matches/{id}/replay-markers
GET    /api/v1/public/matches/{id}/overlay
GET    /api/v1/public/overlays/{slug}
WS     /api/v1/public/matches/{id}/ws
```

## 🗃️ Миграции

```text
0001_initial
0002_competition_formats
0003_identity_and_teams
0004_discord_automation
0005_match_operations
0006_referee_broadcast
0007_live_production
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
- crew-level read/write permissions;
- Discord OAuth2 `state`, redirect allowlist и refresh rotation;
- HttpOnly Secure SameSite cookies;
- ORM и Pydantic validation;
- bot integrations защищены отдельным service token;
- lifecycle и critical actions фиксируются в audit log;
- private markers и production metadata не попадают в public APIs;
- public overlay возвращает только безопасную read model;
- секреты не записываются в логи.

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
- [x] duration, no-show, reschedule и incident analytics;
- [x] multi-referee crew и handoff;
- [x] VOD/replay markers;
- [x] public match WebSocket;
- [x] live SLA alerts и escalation;
- [x] broadcast overlay и embed mode.

### Следующая версия

- автоматический SLA scheduler в delivery worker;
- multi-destination broadcast и failover;
- VOD provider sync и clip export;
- брендируемые overlay templates;
- post-match production report и incident summary.

## 📚 Документация

- [Архитектура](docs/architecture.md)
- [Match Operations](docs/match-operations.md)
- [Organizer Console](docs/organizer-console.md)
- [Referee & Broadcast Center](docs/referee-broadcast.md)
- [Live Production Suite](docs/live-production.md)
- [Live Production API examples](docs/live-production-examples.md)
- [Аккаунты и команды](docs/identity-and-teams.md)
- [Discord Automation](docs/discord-automation.md)
- [Delivery Worker](docs/notifications.md)
- [Развёртывание](docs/deployment.md)
- [Безопасность](SECURITY.md)

## 📄 Лицензия

Проект распространяется по лицензии [MIT](LICENSE).
