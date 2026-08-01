<div align="center">

# 🏆 Tournament Hub

### Единая платформа для проведения турниров в Telegram, Discord и Web

[![Version](https://img.shields.io/badge/version-0.4.0-5865F2)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-22c55e.svg)](LICENSE)

**REST API · WebSocket · Telegram · Discord · React · PostgreSQL · Redis**

> 🚫 Без нейросетей, машинного обучения и внешних AI-сервисов.

</div>

---

## 🌟 Что нового в v0.4

- 🎮 приватные Discord match-room для каждого активного матча;
- 🗂️ автоматическое создание, переиспользование и архивирование каналов;
- 🎖️ роли участника, судьи, финалиста и чемпиона;
- 🔄 идемпотентная синхронизация Discord-ролей;
- 🔐 production-вход через Discord OAuth2;
- 🍪 HttpOnly access/refresh cookies и ротация сессий;
- 📨 delivery worker для Telegram, Discord и email;
- ♻️ exponential backoff, ручной retry и dead-letter очередь;
- 🧙 Telegram FSM и Discord Modal/Select мастера;
- 🧪 37 unit-тестов для турниров, OAuth2, delivery и automation.

## ✨ Основные возможности

### 🏟️ Турниры

- создание турниров и строгий жизненный цикл;
- ручное одобрение и отклонение заявок;
- check-in участников;
- случайный воспроизводимый посев;
- лимит участников;
- публичный slug без раскрытия внутреннего UUID.

### 🧩 Форматы

| Формат | Статус | Возможности |
|---|---:|---|
| Single Elimination | ✅ | BYE, автоматический переход победителя |
| Double Elimination | ✅ | Winners/Losers, Grand Final, Reset Final |
| Round Robin | ✅ | расписание, ничьи, standings, тай-брейки |

### ⚔️ Матчи

- двусторонняя отправка результата;
- автоматическое подтверждение одинаковых результатов;
- спор при конфликте;
- защита от повторной отправки;
- продвижение победителя и проигравшего;
- технические победы и отменённые пустые узлы;
- WebSocket-события об изменениях.

### 📈 Рейтинг и сезоны

- ELO для команд;
- сохранение истории каждого изменения;
- привязка турнира к сезону;
- сезонная таблица по сумме изменений рейтинга;
- глобальный leaderboard.

### 📦 Экспорт

```text
GET /api/v1/tournaments/{id}/export?format=csv
GET /api/v1/tournaments/{id}/export?format=json
GET /api/v1/tournaments/{id}/export?format=xlsx
```

Экспорт содержит метаданные турнира, регистрации, матчи, счёт, победителей и статусы.

### 🔗 Единый аккаунт

- Telegram, Discord и email identities;
- уникальность внешнего аккаунта на всей платформе;
- одноразовые коды в Redis;
- атомарное потребление кода через `GETDEL`;
- запрет удаления последнего способа входа;
- audit log для связывания и отвязки.

### 👥 Команды и ростеры

- создание команды вместе с капитаном;
- приглашения со сроком действия;
- роли `captain`, `deputy`, `player`, `substitute`;
- отдельные лимиты основного состава и запасных;
- roster lock по UTC-времени;
- аудит приглашений, принятия и удаления игроков.

### 🔔 Уведомления

Пользователь выбирает Telegram, Discord, email или отключение доставки и отдельно управляет уведомлениями о командах, турнирах, матчах и спорах.

### 🎮 Discord Automation

- отдельная категория турнира на Discord-сервере;
- закрытые match-room для участников конкретного матча;
- карточка матча и кнопки готовности, результата и вызова судьи;
- политика `archive`, `delete` или `keep`;
- автоматические роли участника, судьи, финалиста и чемпиона;
- Redis-очередь задач и безопасный повторный `/discord_sync`;
- audit log для конфигурации, комнат и ролей.

### 🔐 Discord OAuth2

- Authorization Code flow;
- одноразовый CSRF `state` в Redis;
- allowlist redirect URI;
- access JWT и opaque refresh token в HttpOnly cookies;
- SHA-256 hash refresh token в БД;
- rotation при обновлении и отзыв при logout.

### 📨 Delivery Worker

- PostgreSQL outbox + Redis queue;
- Telegram, Discord DM и SMTP adapters;
- idempotency key для защиты от дублей;
- exponential backoff;
- permanent error и dead-letter status;
- ручной retry из organizer API;
- Prometheus-метрики доставки.

## 🖼️ Интерфейс

| Панель организатора | Double Elimination | Standings |
|---|---|---|
| ![Dashboard](https://placehold.co/640x360/0b1020/a78bfa?text=Tournament+Hub+Dashboard) | ![Double Elimination](https://placehold.co/640x360/0b1020/22c55e?text=Double+Elimination) | ![Standings](https://placehold.co/640x360/0b1020/38bdf8?text=Round+Robin+Standings) |

Веб-панель включает:

- тёмную киберспортивную тему;
- карточки турниров;
- переключение «Сетка / Таблица»;
- масштабирование bracket board;
- быстрый CSV-экспорт;
- переход на публичную страницу;
- адаптивную мобильную версию;
- skeleton и empty states.

## 🧱 Архитектура

```mermaid
flowchart LR
    TG[Telegram Bot] --> API[FastAPI /api/v1]
    DC[Discord Bot] --> API
    WEB[React Organizer Panel] --> API
    PUBLIC[Public Tournament Page] --> API
    WEB <--> WS[WebSocket Gateway]

    API --> APP[Application Services]
    APP --> FORMATS[Bracket Strategies]
    FORMATS --> SE[Single Elimination]
    FORMATS --> DE[Double Elimination]
    FORMATS --> RR[Round Robin]

    APP --> DB[(PostgreSQL)]
    API --> REDIS[(Redis)]
    REDIS --> DELIVERY[Delivery Worker]
    DELIVERY --> TGAPI[Telegram API]
    DELIVERY --> DCAPI[Discord DM API]
    DELIVERY --> SMTP[SMTP]
    REDIS --> DCBOT[Discord Automation Consumer]
    DCBOT --> GUILD[Discord Guild]
```

Слои проекта:

- `domain` — перечисления, узлы сетки и чистые алгоритмы;
- `application` — генерация, progression, standings, ELO и экспорт;
- `infrastructure` — SQLAlchemy, PostgreSQL, Redis, JWT;
- `presentation` — REST API, WebSocket и схемы;
- `apps` — точки входа API, ботов, worker и frontend.

Подробнее: [docs/architecture.md](docs/architecture.md).

## 📁 Структура каталогов

```text
Tournament-Hub/
├── apps/
│   ├── api/                    # FastAPI entrypoint
│   ├── telegram_bot/           # aiogram 3
│   ├── discord_bot/            # discord.py 2
│   ├── worker/                 # фоновые задачи
│   └── frontend/               # React + TypeScript + Vite
├── src/tournament_hub/
│   ├── application/
│   │   ├── brackets.py         # Strategy facade
│   │   ├── matches.py          # progression и BYE settlement
│   │   ├── standings.py        # таблица Round Robin
│   │   ├── rating.py           # ELO
│   │   └── exports.py          # CSV / JSON / XLSX
│   ├── domain/
│   │   ├── brackets.py         # чистые генераторы сеток
│   │   ├── enums.py
│   │   └── exceptions.py
│   ├── infrastructure/
│   │   ├── models.py           # SQLAlchemy-модели
│   │   ├── database.py
│   │   ├── security.py
│   │   └── config.py
│   └── presentation/
│       ├── routes/
│       │   ├── tournaments.py
│       │   ├── matches.py
│       │   ├── seasons.py
│       │   ├── exports.py
│       │   ├── identities.py
│       │   ├── teams.py
│       │   ├── notifications.py
│       │   ├── delivery.py
│       │   ├── oauth.py
│       │   ├── discord_automation.py
│       │   └── wizards.py
│       └── api.py
├── migrations/                 # Alembic 0001–0004
├── tests/                      # 37 unit-тестов
├── docs/                       # русская документация
├── nginx/
├── docker-compose.yml
└── pyproject.toml
```

## 🚀 Быстрый запуск через Docker

### 1. Клонирование

```bash
git clone https://github.com/Onmaynec/Tournament-Hub.git
cd Tournament-Hub
cp .env.example .env
```

### 2. Настройка секретов

Измените минимум:

```dotenv
APP_SECRET_KEY=replace-with-a-long-random-secret
TELEGRAM_BOT_TOKEN=
DISCORD_BOT_TOKEN=
DISCORD_CLIENT_ID=
DISCORD_CLIENT_SECRET=
BOT_SERVICE_TOKEN=replace-with-a-long-service-secret
```

### 3. Запуск API, PostgreSQL, Redis и панели

```bash
docker compose up --build
```

### 4. Запуск Telegram и Discord

```bash
docker compose --profile bots up --build
```

После запуска доступны:

- 🌐 панель: `http://localhost`;
- 📚 Swagger: `http://localhost/api/docs`;
- 🧾 OpenAPI: `http://localhost/api/openapi.json`;
- ❤️ health: `http://localhost/health`;
- ✅ readiness: `http://localhost/ready`;
- 📊 metrics: `http://localhost/metrics`.

## 🧑‍💻 Локальная разработка

```bash
python -m venv .venv
source .venv/bin/activate          # Linux / macOS
# .venv\Scripts\activate         # Windows PowerShell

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

## 🗃️ Миграции

```bash
alembic upgrade head
alembic current
alembic downgrade -1
```

Миграция `0002_competition_formats` добавляет турнирные форматы, сезоны и историю рейтинга.

Миграция `0003_identity_and_teams` добавляет:

- уникальные Telegram/Discord identities;
- приглашения и роли состава;
- roster lock и лимиты;
- настройки уведомлений.

Миграция `0004_discord_automation` добавляет:

- Discord guild config и match-room registry;
- OAuth refresh sessions;
- notification outbox и delivery statuses.

Подробнее: [docs/database.md](docs/database.md).

## 🔌 Основные API endpoints

### Турниры

```text
GET    /api/v1/tournaments
POST   /api/v1/tournaments
POST   /api/v1/tournaments/{id}/open-registration
POST   /api/v1/tournaments/{id}/close-registration
POST   /api/v1/tournaments/{id}/generate-bracket
GET    /api/v1/tournaments/{id}/bracket
GET    /api/v1/tournaments/{id}/standings
GET    /api/v1/tournaments/{id}/export?format=csv|json|xlsx
GET    /api/v1/public/tournaments/{slug}
```

### Матчи

```text
POST   /api/v1/matches/{id}/results
POST   /api/v1/matches/{id}/disputes
GET    /api/v1/leaderboard
```

### Сезоны

```text
GET    /api/v1/seasons
POST   /api/v1/seasons
POST   /api/v1/seasons/{id}/start
POST   /api/v1/seasons/{id}/complete
GET    /api/v1/seasons/{id}/leaderboard
GET    /api/v1/seasons/{id}/tournaments
```

### Аккаунты и команды

```text
GET    /api/v1/me/identities
POST   /api/v1/account-links/codes
POST   /api/v1/account-links/confirm
DELETE /api/v1/me/identities/{identity_id}
GET    /api/v1/teams
POST   /api/v1/teams
GET    /api/v1/teams/{id}/roster
POST   /api/v1/teams/{id}/invitations
POST   /api/v1/team-invitations/{token}/accept
PUT    /api/v1/teams/{id}/roster-lock
GET    /api/v1/me/notification-preferences
PATCH  /api/v1/me/notification-preferences
```

### Discord Automation

```text
GET    /api/v1/tournaments/{id}/discord
PUT    /api/v1/tournaments/{id}/discord
POST   /api/v1/tournaments/{id}/discord/sync
GET    /api/v1/integrations/discord/tasks/next
GET    /api/v1/integrations/discord/matches/{id}/room-plan
PUT    /api/v1/integrations/discord/matches/{id}/room
GET    /api/v1/integrations/discord/tournaments/{id}/role-plan
```

### OAuth2 и доставка

```text
GET    /api/v1/auth/discord/login
GET    /api/v1/auth/discord/callback
POST   /api/v1/auth/refresh
POST   /api/v1/auth/logout
GET    /api/v1/auth/session
POST   /api/v1/notifications/events
GET    /api/v1/notifications/outbox
POST   /api/v1/notifications/outbox/{id}/retry
```

### Система

```text
POST   /api/v1/users
POST   /api/v1/auth/dev-token
WS     /api/v1/ws/tournaments/{id}
GET    /health
GET    /ready
GET    /metrics
```

## 🤖 Telegram-команды

| Команда | Назначение |
|---|---|
| `/start` | главное меню |
| `/help` | справочник |
| `/team_create` | FSM-мастер команды |
| `/tournament_create` | FSM-мастер турнира |
| `/cancel` | отменить активный мастер |
| `/tournaments` | турниры и их UUID |
| `/bracket <ID>` | сетка турнира |
| `/standings <ID>` | standings Round Robin |
| `/rating` | глобальный рейтинг |
| `/profile` | единый профиль |
| `/link discord` | код привязки Discord |
| `/link <КОД>` | подтверждение обратной привязки |
| `/unlink discord` | отвязка Discord |

## 🎮 Discord slash-команды

| Команда | Назначение |
|---|---|
| `/discord_configure tournament_id:` | создать категорию и роли |
| `/discord_sync tournament_id:` | синхронизировать комнаты и роли |
| `/team_create` | Discord Modal создания команды |
| `/tournament_create tournament_format:` | Modal/Select создания турнира |
| `/tournament_list` | список турниров |
| `/tournament_bracket tournament_id:` | сетка турнира |
| `/tournament_standings tournament_id:` | таблица турнира |
| `/rating` | глобальный рейтинг |
| `/profile` | единый профиль |
| `/link code:` | подтверждение кода Telegram |
| `/link_telegram` | код привязки Telegram |
| `/unlink_telegram` | отвязка Telegram |

Подробности: [docs/bot-commands.md](docs/bot-commands.md).

## 🔑 Переменные окружения

| Переменная | Назначение |
|---|---|
| `APP_ENV` | `development`, `test` или `production` |
| `APP_SECRET_KEY` | подпись JWT |
| `DATABASE_URL` | async SQLAlchemy URL PostgreSQL |
| `REDIS_URL` | Redis для очередей и событий |
| `API_BASE_URL` | адрес API для ботов |
| `PUBLIC_BASE_URL` | публичный URL платформы |
| `TELEGRAM_BOT_TOKEN` | BotFather token |
| `DISCORD_BOT_TOKEN` | Discord bot token |
| `DISCORD_CLIENT_ID` | OAuth2 client ID |
| `DISCORD_CLIENT_SECRET` | OAuth2 client secret |
| `DISCORD_REDIRECT_URI` | callback Discord OAuth2 |
| `OAUTH_ALLOWED_REDIRECTS` | allowlist frontend redirect URI |
| `AUTH_COOKIE_SECURE` | Secure для auth cookies |
| `CORS_ORIGINS` | разрешённые frontend origins |
| `BOT_SERVICE_TOKEN` | секрет между API и ботами |
| `LINK_CODE_TTL_SECONDS` | время жизни одноразового кода |
| `DELIVERY_MAX_ATTEMPTS` | лимит повторов доставки |
| `SMTP_HOST` | SMTP-сервер email adapter |
| `LOG_LEVEL` | уровень логирования |

Шаблон: [.env.example](.env.example).

## 🧪 Проверки

```bash
python -m compileall -q src apps tests scripts migrations
ruff check .
mypy src apps
pytest --cov=tournament_hub

cd apps/frontend
npm install
npm run build
```

Текущее unit-покрытие включает:

- Single Elimination;
- Double Elimination для 4 и 8 команд;
- BYE для нечётного количества;
- Round Robin для пяти участников;
- standings и тай-брейки;
- ELO, включая ничью;
- CSV, JSON и XLSX;
- состояния турнира;
- одноразовые link codes;
- правила roster lock и лимитов состава;
- OAuth state и refresh token hashing;
- delivery envelope, idempotency и retry policy;
- Discord channel naming и task keys;
- FSM lifecycle, cancel и expiration.

## 🛡️ Безопасность

- секреты не хранятся в исходниках;
- JWT и RBAC для защищённых действий;
- Pydantic-валидация входных данных;
- ORM вместо ручной конкатенации SQL;
- ограничение повторной отправки результата;
- audit-модель для критичных действий;
- контейнер backend запускается не от root;
- публичный URL использует slug, а не UUID.

Подробнее: [SECURITY.md](SECURITY.md).

## 🗺️ Roadmap

### Готово

- [x] FastAPI + PostgreSQL + Redis;
- [x] Telegram и Discord MVP;
- [x] Single / Double Elimination и Round Robin;
- [x] ELO, сезоны, export и public pages;
- [x] единый аккаунт Telegram ↔ Discord;
- [x] приглашения, роли состава и roster lock;
- [x] Discord match-room и tournament roles;
- [x] Discord OAuth2;
- [x] Telegram FSM и Discord Modal/Select мастера;
- [x] delivery worker, retry и dead-letter;
- [x] Docker + CI.

### Следующая версия

- BO1 / BO3 / BO5 и карты серии;
- map pool и veto;
- расписание, переносы и match check-in;
- технические результаты и замены состава;
- календарь и `.ics` export.

## 📚 Документация

- [Архитектура](docs/architecture.md)
- [База данных](docs/database.md)
- [Алгоритмы сеток](docs/bracket-algorithms.md)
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
