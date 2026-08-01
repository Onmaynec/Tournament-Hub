<div align="center">

# 🏆 Tournament Hub

### Единая платформа для проведения турниров в Telegram, Discord и Web

[![Version](https://img.shields.io/badge/version-0.5.0-f59e0b)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-22c55e.svg)](LICENSE)

**REST API · WebSocket · Telegram · Discord · React · PostgreSQL · Redis**

> 🚫 Без нейросетей, машинного обучения и внешних AI-сервисов.

</div>

---

## 🌟 Что нового в v0.5

- 🧩 серии **BO1 / BO3 / BO5**;
- 🗺️ map pool на уровне турнира;
- 🚫 пошаговый veto: pick, ban и automatic decider;
- 🎯 отдельные карты и покарточный результат;
- 🗓️ расписание, match check-in и grace period;
- 🔄 запросы переноса с решением организатора;
- ⚠️ технические результаты без изменения ELO;
- 🔁 матчевые замены на зарегистрированного substitute;
- 📅 экспорт расписания в `.ics`;
- 📜 audit log, WebSocket-события и уведомления участников;
- 🗃️ миграция `0005_match_operations`.

Подробности: [docs/match-operations.md](docs/match-operations.md).

## ✨ Возможности

### 🏟️ Турниры и сетки

- строгий жизненный цикл турнира;
- регистрации, одобрение и check-in;
- воспроизводимый посев;
- Single Elimination с BYE;
- Double Elimination с Winners/Losers Bracket, Grand Final и Reset Final;
- Round Robin со standings и тай-брейками;
- публичный slug без раскрытия UUID.

### ⚔️ Match Operations

- формат серии наследуется от турнира и может быть изменён для матча;
- BO3/BO5 завершаются только покарточно;
- сервер контролирует очередь veto и доступность карт;
- decider выбирается автоматически;
- серия автоматически завершается после нужного количества побед;
- победитель и проигравший продвигаются по сетке;
- расписание формирует окно check-in;
- перенос сбрасывает check-in обеих команд;
- технические исходы не влияют на ELO;
- замены не переписывают глобальный ростер;
- Discord room архивируется после завершения серии.

### 📈 Рейтинг и сезоны

- ELO для команд;
- история каждого изменения;
- сезоны и сезонный leaderboard;
- глобальная таблица рейтинга;
- CSV, JSON и XLSX export.

### 👥 Единый аккаунт и команды

- Telegram, Discord и email identities;
- одноразовые коды привязки через Redis `GETDEL`;
- роли капитана, заместителя, игрока и запасного;
- приглашения с TTL;
- лимиты основного и запасного состава;
- roster lock и audit log;
- пользовательские настройки уведомлений.

### 🎮 Discord Automation

- приватные match-room;
- отдельная категория турнира;
- права участников, судей и организаторов;
- роли участника, судьи, финалиста и чемпиона;
- идемпотентная синхронизация;
- lifecycle `archive`, `delete` или `keep`;
- Discord OAuth2 Authorization Code flow;
- HttpOnly access/refresh cookies и rotation.

### 📨 Delivery Worker

- PostgreSQL outbox + Redis queue;
- Telegram, Discord DM и SMTP adapters;
- idempotency key;
- exponential backoff;
- permanent error и dead-letter;
- ручной retry;
- Prometheus-метрики.

## 🧱 Архитектура

```mermaid
flowchart LR
    TG[Telegram Bot] --> API[FastAPI /api/v1]
    DC[Discord Bot] --> API
    WEB[React Organizer Panel] --> API
    PUBLIC[Public Tournament Page] --> API
    WEB <--> WS[WebSocket Gateway]

    API --> APP[Application Services]
    APP --> BRACKETS[Bracket Strategies]
    APP --> OPS[Match Operations]
    APP --> DB[(PostgreSQL)]
    API --> REDIS[(Redis)]

    REDIS --> DELIVERY[Delivery Worker]
    DELIVERY --> TGAPI[Telegram API]
    DELIVERY --> DCAPI[Discord API]
    DELIVERY --> SMTP[SMTP]

    REDIS --> AUTOMATION[Discord Automation]
    AUTOMATION --> GUILD[Discord Guild]
```

Слои:

- `domain` — перечисления, исключения и чистые правила;
- `application` — сетки, progression, standings, ELO, delivery и match operations;
- `infrastructure` — SQLAlchemy, PostgreSQL, Redis, JWT и adapters;
- `presentation` — REST, WebSocket и Pydantic schemas;
- `apps` — API, Telegram, Discord, worker и frontend.

## 📁 Структура

```text
Tournament-Hub/
├── apps/
│   ├── api/
│   ├── telegram_bot/
│   ├── discord_bot/
│   ├── worker/
│   └── frontend/
├── src/tournament_hub/
│   ├── application/
│   │   ├── brackets.py
│   │   ├── matches.py
│   │   ├── match_operations.py
│   │   ├── standings.py
│   │   ├── rating.py
│   │   ├── notifications.py
│   │   └── delivery.py
│   ├── domain/
│   ├── infrastructure/
│   └── presentation/
│       └── routes/
│           ├── tournaments.py
│           ├── matches.py
│           └── match_operations.py
├── migrations/                 # Alembic 0001–0005
├── tests/
├── docs/
├── docker-compose.yml
└── pyproject.toml
```

## 🚀 Быстрый запуск

```bash
git clone https://github.com/Onmaynec/Tournament-Hub.git
cd Tournament-Hub
cp .env.example .env
```

Измените минимум:

```dotenv
APP_SECRET_KEY=replace-with-a-long-random-secret
BOT_SERVICE_TOKEN=replace-with-a-long-service-secret
TELEGRAM_BOT_TOKEN=
DISCORD_BOT_TOKEN=
DISCORD_CLIENT_ID=
DISCORD_CLIENT_SECRET=
```

Запуск основного контура:

```bash
docker compose up --build
```

Запуск с ботами:

```bash
docker compose --profile bots up --build
```

После запуска:

- панель: `http://localhost`;
- Swagger: `http://localhost/api/docs`;
- OpenAPI: `http://localhost/api/openapi.json`;
- health: `http://localhost/health`;
- readiness: `http://localhost/ready`;
- metrics: `http://localhost/metrics`.

## 🧑‍💻 Локальная разработка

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

## 🔌 Основные API endpoints

### Турниры

```text
GET    /api/v1/tournaments
POST   /api/v1/tournaments
POST   /api/v1/tournaments/{id}/generate-bracket
GET    /api/v1/tournaments/{id}/bracket
GET    /api/v1/tournaments/{id}/standings
GET    /api/v1/tournaments/{id}/export?format=csv|json|xlsx
GET    /api/v1/public/tournaments/{slug}
```

### Match Operations

```text
PUT    /api/v1/tournaments/{id}/map-pool
GET    /api/v1/tournaments/{id}/map-pool
PUT    /api/v1/matches/{id}/schedule
POST   /api/v1/matches/{id}/check-in
POST   /api/v1/matches/{id}/veto
GET    /api/v1/matches/{id}/veto
GET    /api/v1/matches/{id}/maps
POST   /api/v1/matches/{id}/maps/{number}/result
POST   /api/v1/matches/{id}/reschedule-requests
POST   /api/v1/reschedule-requests/{id}/resolve
POST   /api/v1/matches/{id}/technical-result
POST   /api/v1/matches/{id}/substitutions
GET    /api/v1/matches/{id}/substitutions
GET    /api/v1/tournaments/{id}/calendar.ics
```

### Аккаунты, команды и Discord

```text
GET    /api/v1/me/identities
POST   /api/v1/account-links/codes
POST   /api/v1/account-links/confirm
GET    /api/v1/teams
POST   /api/v1/teams
GET    /api/v1/teams/{id}/roster
POST   /api/v1/teams/{id}/invitations
GET    /api/v1/tournaments/{id}/discord
PUT    /api/v1/tournaments/{id}/discord
POST   /api/v1/tournaments/{id}/discord/sync
GET    /api/v1/auth/discord/login
POST   /api/v1/auth/refresh
POST   /api/v1/auth/logout
```

## 🗃️ Миграции

```bash
alembic upgrade head
alembic current
alembic downgrade -1
```

- `0001_initial` — базовые сущности;
- `0002_competition_formats` — форматы, сезоны и рейтинг;
- `0003_identity_and_teams` — identities, ростеры и preferences;
- `0004_discord_automation` — OAuth, Discord rooms и outbox;
- `0005_match_operations` — серии, карты, veto, расписание, переносы и замены.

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

- JWT и RBAC для защищённых действий;
- OAuth `state` с TTL и allowlist redirect URI;
- opaque refresh token хранится только как SHA-256 hash;
- HttpOnly Secure SameSite cookies;
- bot integrations защищены отдельным service token;
- ORM и Pydantic validation;
- технические результаты доступны только организаторам;
- veto и check-in проверяют команду и полномочия;
- секреты и приватные сообщения не записываются в логи;
- критичные действия фиксируются в audit log.

Подробнее: [SECURITY.md](SECURITY.md).

## 🗺️ Roadmap

### Готово

- [x] Single / Double Elimination и Round Robin;
- [x] ELO, сезоны, export и public pages;
- [x] единый Telegram ↔ Discord аккаунт;
- [x] команды, приглашения и roster lock;
- [x] Discord rooms, roles и OAuth2;
- [x] delivery worker и dead-letter;
- [x] Telegram FSM и Discord Modal/Select;
- [x] BO1 / BO3 / BO5, map pool и veto;
- [x] расписание, переносы и match check-in;
- [x] технические результаты, замены и `.ics`.

### Следующая версия

- referee console для live-управления матчем;
- stream links и broadcast metadata;
- расширенная публичная match page;
- аналитика длительности, no-show и переносов;
- web-интерфейс map veto и расписания.

## 📚 Документация

- [Архитектура](docs/architecture.md)
- [База данных](docs/database.md)
- [Алгоритмы сеток](docs/bracket-algorithms.md)
- [Match Operations](docs/match-operations.md)
- [Сезоны и экспорт](docs/seasons-and-exports.md)
- [Аккаунты и команды](docs/identity-and-teams.md)
- [Discord Automation](docs/discord-automation.md)
- [Discord OAuth2](docs/oauth2.md)
- [Delivery Worker](docs/notifications.md)
- [Команды ботов](docs/bot-commands.md)
- [Развёртывание](docs/deployment.md)
- [Вклад в проект](CONTRIBUTING.md)
- [Безопасность](SECURITY.md)

## 📄 Лицензия

Проект распространяется по лицензии [MIT](LICENSE).
