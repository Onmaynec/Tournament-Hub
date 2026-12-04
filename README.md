<div align="center">

# 🏆 Tournament Hub

### Турниры в Telegram, Discord и Web — от регистрации до отказоустойчивого live-production

[![Версия](https://img.shields.io/badge/version-0.11.0-22d3ee)](CHANGELOG.md)
[![Проверки](https://github.com/Onmaynec/Tournament-Hub/actions/workflows/ci.yml/badge.svg)](https://github.com/Onmaynec/Tournament-Hub/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-22c55e.svg)](LICENSE)

**FastAPI · React · PostgreSQL · Redis · Telegram · Discord · WebSocket**

> 🚫 Без нейросетей, машинного обучения и внешних AI-сервисов.

</div>

---

> **Статус:** версия 0.11.0 в `main`, проверенная автоматическими тестами. Для эксплуатации нужны собственные PostgreSQL, Redis и настройки интеграций; внешние провайдеры проверяются на своём стенде.

## Что нового в v0.11

- исторические снимки надёжности активных турниров;
- availability, redundancy coverage, failover readiness и health score;
- error budget, burn rate и тренды по заданному окну;
- периодический сбор с Redis-lock и удалением старых снимков по retention policy;
- SLO API и консоль `/slo.html?id=<TOURNAMENT_UUID>`;
- миграция `0010_slo_intelligence`.

[Руководство по SLO](docs/slo-intelligence.md).

## Что нового в v0.10

- 🔐 подписанные HMAC-SHA256 provider webhooks;
- 🕒 timestamp replay window и idempotent event receipts;
- 🧩 provider adapter SDK с подключаемыми extension modules;
- ✂️ отдельный clip-processing worker;
- 🔒 PostgreSQL `SKIP LOCKED`, leases и stale-job recovery;
- ♻️ exponential backoff и ограничение попыток;
- 📡 provider-driven VOD, clip и broadcast health events;
- 📄 PDF/CSV exports production reports;
- 🖥️ Media Pipeline Console;
- 🗃️ миграция `0009_provider_media_pipeline`.

Документация: [docs/provider-media-pipeline.md](docs/provider-media-pipeline.md).

## Возможности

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

### 🔌 Provider Gateway & Media Pipeline

- provider-specific HMAC-SHA256 secrets;
- constant-time signature verification;
- configurable timestamp replay protection;
- уникальные `(provider, event_id)` receipts;
- strict allowlist вместо хранения raw webhook payload;
- события `vod.synced`, `clip.processing`, `clip.ready`, `clip.failed`, `broadcast.health`;
- provider adapter registry и внешние extension modules;
- отдельный clip worker с lease, retry и stale-job recovery;
- CSV с UTF-8 BOM и локально генерируемый PDF;
- production-only event history и report downloads.

## 🌐 Web-страницы

```text
/                                   # Organizer Console
/referee.html?id=<MATCH_UUID>        # Referee Console
/production.html?id=<MATCH_UUID>     # Live Production Suite
/reliability.html?id=<MATCH_UUID>    # Broadcast Reliability
/media.html?id=<MATCH_UUID>          # Provider Media Pipeline
/slo.html?id=<TOURNAMENT_UUID>       # SLO Dashboard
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
    MEDIA[Media Pipeline Console] --> API
    PROVIDER[Signed Provider Webhooks] --> API
    PUBLIC[Public Match] <--> MWS[Match WebSocket]
    OVERLAY[Branded Overlay] <--> MWS

    API --> APP[Application Services]
    APP --> DB[(PostgreSQL)]
    API --> REDIS[(Redis)]
    REDIS --> DELIVERY[Delivery + SLA Worker]
    REDIS --> CLIPS[Clip Processing Worker]
    REDIS --> AUTOMATION[Discord Automation]
```

Слои:

- `domain` — enums, exceptions и чистые правила;
- `application` — сетки, ELO, state machines, SLA, failover, provider SDK и exports;
- `infrastructure` — SQLAlchemy, PostgreSQL, Redis, JWT и provider-neutral models;
- `presentation` — REST, WebSocket и Pydantic schemas;
- `apps` — API, delivery/SLA worker, clip worker, боты и Vite frontend.

## Быстрый старт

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


## 🔐 Provider Gateway и clip worker

```dotenv
PROVIDER_WEBHOOK_SECRET_TWITCH=
PROVIDER_WEBHOOK_SECRET_YOUTUBE=
PROVIDER_WEBHOOK_SECRET_KICK=
PROVIDER_WEBHOOK_SECRET_VK=
PROVIDER_WEBHOOK_SECRET_CUSTOM=
PROVIDER_WEBHOOK_TOLERANCE_SECONDS=300
PROVIDER_ADAPTER_MODULES=
CLIP_WORKER_POLL_SECONDS=3
CLIP_WORKER_MAX_ATTEMPTS=5
CLIP_WORKER_LEASE_SECONDS=60
CLIP_WORKER_RETRY_BASE_SECONDS=5
```

Для каждого provider используется отдельный случайный secret. JWT и bot service token повторно использовать нельзя.

Prometheus metrics:

```text
tournament_hub_clip_worker_processed_total
tournament_hub_clip_worker_failures_total
tournament_hub_clip_worker_queue_depth
tournament_hub_clip_worker_last_heartbeat_timestamp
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


### Provider Gateway & Media Pipeline

```text
POST   /api/v1/provider-webhooks/{provider}
GET    /api/v1/provider-adapters
GET    /api/v1/matches/{id}/provider-events
GET    /api/v1/matches/{id}/production-report.csv
GET    /api/v1/matches/{id}/production-report.pdf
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
0009_provider_media_pipeline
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
- webhook signatures проверяются constant-time и ограничены replay window;
- raw webhook bodies и authorization tokens не сохраняются;
- duplicate provider event IDs обрабатываются идемпотентно;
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
- [x] post-match production reports;
- [x] signed provider webhooks и adapter SDK;
- [x] отдельный clip-processing worker;
- [x] PDF/CSV production report exports;
- [x] исторические снимки надёжности и SLO trends.

### Следующая версия

- organization workspaces и multi-tenancy;
- provider credential vault и secret rotation;
- clip worker horizontal autoscaling dashboard.

## Документация

- [Архитектура](docs/architecture.md)
- [Match Operations](docs/match-operations.md)
- [Organizer Console](docs/organizer-console.md)
- [Referee & Broadcast Center](docs/referee-broadcast.md)
- [Live Production Suite](docs/live-production.md)
- [Broadcast Reliability](docs/broadcast-reliability.md)
- [Provider Gateway & Media Pipeline](docs/provider-media-pipeline.md)
- [SLO Intelligence](docs/slo-intelligence.md)
- [История версий](CHANGELOG.md)
- [Разработка и вклад](CONTRIBUTING.md)
- [Аккаунты и команды](docs/identity-and-teams.md)
- [Discord Automation](docs/discord-automation.md)
- [Delivery Worker](docs/notifications.md)
- [Развёртывание](docs/deployment.md)
- [Безопасность](SECURITY.md)

## Развитие

Задачи обсуждаются в [Issues](https://github.com/Onmaynec/Tournament-Hub/issues); опубликованные версии — в [Releases](https://github.com/Onmaynec/Tournament-Hub/releases).

## Лицензия

Проект распространяется по лицензии [MIT](LICENSE).
