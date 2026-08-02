<div align="center">

# 🏆 Tournament Hub

### Турниры в Telegram, Discord и Web — от регистрации до отказоустойчивого live-production

[![Version](https://img.shields.io/badge/version-0.9.0-22d3ee)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-22c55e.svg)](LICENSE)

**FastAPI · React · PostgreSQL · Redis · Telegram · Discord · WebSocket**

> 🚫 Без нейросетей, машинного обучения и внешних AI-сервисов.

</div>

---

## 🌟 Что нового в v0.9

- ⏱️ автоматический SLA scheduler в delivery worker;
- 🔒 Redis-lock для нескольких worker-инстансов;
- 📡 multi-destination broadcast;
- 🩺 health score, failure counter и автоматический failover;
- 🎬 provider-neutral VOD sync;
- ✂️ clip export из replay markers;
- 🎨 брендируемые overlay templates;
- 📋 post-match production report с grade A–F;
- 🖥️ отдельная Broadcast Reliability Console;
- 🗃️ миграция `0008_broadcast_reliability`.

Документация: [docs/broadcast-reliability.md](docs/broadcast-reliability.md).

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

- назначение lead referee на матч;
- live lifecycle `start → pause → resume → end`;
- активное время без учёта пауз;
- warnings, penalties и technical incidents;
- Twitch, YouTube, Kick, VK и custom broadcast metadata;
- публичный безопасный match timeline.

### 🎬 Live Production Suite

Crew roles:

- `lead_referee` — lifecycle, incidents и handoff;
- `assistant_referee` — markers и production actions;
- `observer` — read-only production console;
- `producer` — broadcast, markers и overlay.

Production-возможности:

- атомарная смена lead referee;
- replay markers по серверному active clock;
- SLA alerts и severity escalation;
- public match-specific WebSocket;
- browser-source overlay для OBS и vMix;
- transparent, dark и light themes.

### 📡 Broadcast Reliability

#### SLA scheduler

Delivery worker автоматически проверяет:

- просроченный check-in;
- задержку старта;
- длинную паузу;
- live match без активного broadcast.

Redis-lock гарантирует один scan на интервал даже при нескольких worker-инстансах. Нарушения обновляются идемпотентно, а восстановившиеся SLA автоматически закрываются.

#### Multi-destination и failover

Для матча можно настроить primary и несколько standby destinations. Каждое направление хранит:

- platform и stream URL;
- priority;
- status;
- health score;
- failure count;
- provider metadata.

При отказе primary Tournament Hub выбирает лучший доступный резерв. Активное направление синхронизируется с legacy `MatchBroadcast`, поэтому старые клиенты продолжают работать.

#### VOD и clips

- Twitch, YouTube, Kick, VK и custom VOD assets;
- provider video ID и безопасная metadata;
- replay marker → clip job;
- серверный pre-roll/post-roll;
- защита от выхода таймкода за границы VOD;
- состояния `queued`, `processing`, `ready`, `failed`.

#### Branded overlays

Tournament-level templates поддерживают:

- `scorebar`, `compact`, `lower_third`;
- transparent, dark и light themes;
- primary/accent/text colors;
- logo URL и sponsor text.

Произвольный CSS не принимается: public overlay получает только безопасные design tokens.

#### Production report

После завершения матча создаётся версионируемый отчёт:

- active и pause duration;
- crew и handoffs;
- incidents и SLA alerts;
- replay markers, VOD и clips;
- destination failures;
- grade A–F;
- детерминированный summary.

## 🌐 Web-страницы

```text
/                                   # Organizer Console
/referee.html?id=<MATCH_UUID>        # Referee Console
/production.html?id=<MATCH_UUID>     # Live Production Suite
/reliability.html?id=<MATCH_UUID>    # Broadcast Reliability
/match.html?id=<MATCH_UUID>          # Public Match Center
/overlay.html?slug=<OVERLAY_SLUG>    # Branded OBS/vMix source
```

Public Match Center и overlay используют WebSocket с fallback reload.

## 🧱 Архитектура

```mermaid
flowchart LR
    TG[Telegram Bot] --> API[FastAPI /api/v1]
    DC[Discord Bot] --> API
    ORG[Organizer Console] --> API
    REF[Referee Console] --> API
    PROD[Production Console] --> API
    REL[Reliability Console] --> API
    PUBLIC[Public Match] <--> MWS[Match WebSocket]
    OVERLAY[Branded Overlay] <--> MWS

    API --> APP[Application Services]
    APP --> DB[(PostgreSQL)]
    API --> REDIS[(Redis)]
    REDIS --> DELIVERY[Delivery + SLA Worker]
    REDIS --> AUTOMATION[Discord Automation]
```

Слои:

- `domain` — enums, exceptions и чистые правила;
- `application` — сетки, ELO, state machines, SLA, failover и report grading;
- `infrastructure` — SQLAlchemy, PostgreSQL, Redis, JWT и provider-neutral models;
- `presentation` — REST, WebSocket и Pydantic schemas;
- `apps` — API, worker, боты и Vite frontend.

## 🚀 Быстрый запуск

```bash
git clone https://github.com/Onmaynec/Tournament-Hub.git
cd Tournament-Hub
cp .env.example .env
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

## ⚙️ SLA scheduler

```dotenv
SLA_SCHEDULER_ENABLED=true
SLA_SCHEDULER_INTERVAL_SECONDS=30
SLA_CHECK_IN_GRACE_SECONDS=300
SLA_START_DELAY_SECONDS=600
SLA_LONG_PAUSE_SECONDS=300
SLA_BROADCAST_OFFLINE_SECONDS=120
```

Prometheus metrics:

```text
tournament_hub_sla_scans_total
tournament_hub_sla_opened_total
tournament_hub_sla_resolved_total
tournament_hub_sla_last_scan_timestamp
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

### Referee & Live Production

```text
PUT    /api/v1/matches/{id}/referee
GET    /api/v1/matches/{id}/live-console
POST   /api/v1/matches/{id}/live/{action}
POST   /api/v1/matches/{id}/timeline
PUT    /api/v1/matches/{id}/broadcast
GET    /api/v1/matches/{id}/production-console
PUT    /api/v1/matches/{id}/crew/{user_id}
POST   /api/v1/matches/{id}/crew/handoff
POST   /api/v1/matches/{id}/replay-markers
PUT    /api/v1/matches/{id}/overlay
WS     /api/v1/public/matches/{id}/ws
```

### Broadcast Reliability

```text
GET    /api/v1/matches/{id}/reliability-console
POST   /api/v1/matches/{id}/broadcast-destinations
PUT    /api/v1/broadcast-destinations/{id}/health
POST   /api/v1/matches/{id}/broadcast-failover
GET    /api/v1/matches/{id}/vod-assets
POST   /api/v1/matches/{id}/vod-assets/sync
POST   /api/v1/matches/{id}/clip-exports
PUT    /api/v1/clip-exports/{id}
GET    /api/v1/tournaments/{id}/overlay-templates
POST   /api/v1/tournaments/{id}/overlay-templates
PUT    /api/v1/matches/{id}/overlay-template
GET    /api/v1/public/overlays/{slug}/render
POST   /api/v1/matches/{id}/production-report
GET    /api/v1/matches/{id}/production-report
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
0008_broadcast_reliability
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
- bot integrations защищены отдельным service token;
- provider credentials не сохраняются в VOD assets;
- stream/VOD/logo/clip URLs валидируются;
- overlay использует только безопасные design tokens;
- public APIs не возвращают private markers, crew notes, SLA internals или audit metadata;
- критические действия записываются в audit log.

Подробнее: [SECURITY.md](SECURITY.md).

## 🗺️ Roadmap

### Готово

- [x] Single / Double Elimination и Round Robin;
- [x] ELO, сезоны, exports и public tournament pages;
- [x] identity linking, команды и roster lock;
- [x] Discord automation и delivery worker;
- [x] BO1 / BO3 / BO5, map pool, veto и match operations;
- [x] Organizer Console;
- [x] Referee Console и public live match;
- [x] multi-referee crew и handoff;
- [x] VOD/replay markers;
- [x] public match WebSocket;
- [x] live SLA alerts и escalation;
- [x] broadcast overlay и embed mode;
- [x] automatic SLA scheduler;
- [x] multi-destination broadcast и failover;
- [x] VOD provider sync и clip export workflow;
- [x] branded overlay templates;
- [x] post-match production reports.

### Следующая версия

- signed provider webhooks и adapter SDK;
- отдельный clip-processing worker;
- PDF/CSV production report export;
- organization workspaces и multi-tenancy;
- reliability history dashboard и SLO trends.

## 📚 Документация

- [Архитектура](docs/architecture.md)
- [Match Operations](docs/match-operations.md)
- [Organizer Console](docs/organizer-console.md)
- [Referee & Broadcast Center](docs/referee-broadcast.md)
- [Live Production Suite](docs/live-production.md)
- [Broadcast Reliability](docs/broadcast-reliability.md)
- [Аккаунты и команды](docs/identity-and-teams.md)
- [Discord Automation](docs/discord-automation.md)
- [Delivery Worker](docs/notifications.md)
- [Развёртывание](docs/deployment.md)
- [Безопасность](SECURITY.md)

## 📄 Лицензия

Проект распространяется по лицензии [MIT](LICENSE).
