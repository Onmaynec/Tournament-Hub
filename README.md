<div align="center">

# 🏆 Tournament Hub

### Кроссплатформенная система управления игровыми турнирами

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Telegram + Discord + REST API + WebSocket + Web-панель в одной системе.**

</div>

---

## ✨ Что умеет проект

- 🏟️ создавать турниры и управлять их жизненным циклом;
- 👥 регистрировать команды и отдельных игроков;
- ✅ проводить check-in и ручное одобрение заявок;
- 🧩 генерировать сетку **Single Elimination** с корректной обработкой `BYE`;
- ⚔️ принимать и подтверждать результаты матчей;
- ⚖️ открывать споры при конфликте результатов;
- 📈 рассчитывать рейтинг ELO;
- 🤖 работать одновременно через Telegram и Discord;
- 🔌 предоставлять REST API и WebSocket-события;
- 🐳 запускаться одной командой через Docker Compose;
- 🧪 проверяться unit-тестами; CI подготовлен для расширения integration-покрытия.

> Проект принципиально не использует AI, машинное обучение или внешние нейросетевые сервисы.

## 🖼️ Предпросмотр

| Панель организатора | Турнирная сетка | Управление матчем |
|---|---|---|
| ![Dashboard placeholder](https://placehold.co/640x360/0b1020/7c3aed?text=Tournament+Dashboard) | ![Bracket placeholder](https://placehold.co/640x360/0b1020/22c55e?text=Interactive+Bracket) | ![Match placeholder](https://placehold.co/640x360/0b1020/f97316?text=Match+Control) |

## 🧱 Архитектура

```mermaid
flowchart LR
    TG[Telegram Bot] --> API[FastAPI REST API]
    DC[Discord Bot] --> API
    WEB[React Web Panel] --> API
    WEB <--> WS[WebSocket Gateway]
    API --> DB[(PostgreSQL)]
    API --> REDIS[(Redis)]
    WORKER[Background Worker] --> DB
    WORKER --> REDIS
    API --> WORKER
```

Код разделён на слои:

- `domain` — сущности, перечисления и бизнес-правила;
- `application` — сервисы турниров, сеток, матчей и рейтинга;
- `infrastructure` — SQLAlchemy, Redis, JWT и внешние интеграции;
- `presentation` — REST API, Telegram и Discord.

Подробности: [docs/architecture.md](docs/architecture.md).

## 📁 Структура

```text
Tournament-Hub/
├── apps/
│   ├── api/              # FastAPI entrypoint
│   ├── telegram_bot/     # aiogram 3
│   ├── discord_bot/      # discord.py 2
│   ├── worker/           # фоновые задачи
│   └── frontend/         # React + TypeScript + Vite
├── src/tournament_hub/
│   ├── application/      # use cases и сервисы
│   ├── domain/           # модели предметной области
│   ├── infrastructure/   # БД, настройки, безопасность
│   └── presentation/     # API routers и WebSocket
├── migrations/           # Alembic
├── tests/                # pytest
├── docs/                 # подробная документация
├── nginx/                # reverse proxy
└── docker-compose.yml
```

## 🚀 Быстрый запуск

### 1. Подготовка

```bash
git clone https://github.com/Onmaynec/Tournament-Hub.git
cd Tournament-Hub
cp .env.example .env
```

Добавьте токены ботов в `.env`, если собираетесь запускать профиль `bots`.

### 2. Запуск API и панели

```bash
docker compose up --build
```

После запуска:

- 🌐 Web: `http://localhost`
- 📚 Swagger: `http://localhost/api/docs`
- ❤️ Health: `http://localhost/health`
- 📊 Metrics: `http://localhost/metrics`

### 3. Запуск ботов

```bash
docker compose --profile bots up --build
```

## 🧑‍💻 Локальная разработка

```bash
python -m venv .venv
source .venv/bin/activate          # Linux/macOS
# .venv\Scripts\activate          # Windows
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
python scripts/seed.py
uvicorn apps.api.main:app --reload
```

## 🔑 Переменные окружения

| Переменная | Назначение |
|---|---|
| `DATABASE_URL` | Async SQLAlchemy URL PostgreSQL |
| `REDIS_URL` | Redis для кэша, кодов и событий |
| `APP_SECRET_KEY` | подпись JWT и служебных токенов |
| `TELEGRAM_BOT_TOKEN` | токен BotFather |
| `DISCORD_BOT_TOKEN` | Discord bot token |
| `DISCORD_CLIENT_ID` | OAuth2 client ID |
| `DISCORD_CLIENT_SECRET` | OAuth2 client secret |
| `CORS_ORIGINS` | разрешённые frontend origins |

Полный шаблон находится в [.env.example](.env.example).

## 🤖 Команды Telegram

| Команда | Описание |
|---|---|
| `/start` | приветствие и главное меню |
| `/help` | справка |
| `/tournaments` | список турниров |
| `/rating` | рейтинг команд |

> Команды создания турниров, управления матчами и профилем входят в следующий этап MVP.

## 🎮 Discord slash-команды

- `/tournament_list`
- `/rating`

> Расширенный набор slash-команд описан в roadmap и будет добавляться поверх общего REST API.

Подробный справочник: [docs/bot-commands.md](docs/bot-commands.md).

## 🔌 Основные API endpoints

```text
POST   /api/v1/users
POST   /api/v1/auth/dev-token
GET    /api/v1/tournaments
POST   /api/v1/tournaments
POST   /api/v1/tournaments/{id}/open-registration
POST   /api/v1/tournaments/{id}/registrations
POST   /api/v1/tournaments/{id}/generate-bracket
GET    /api/v1/tournaments/{id}/bracket
POST   /api/v1/matches/{id}/results
POST   /api/v1/matches/{id}/disputes
GET    /api/v1/leaderboard
WS     /api/v1/ws/tournaments/{id}
```

## 🧪 Проверки

```bash
ruff check .
mypy src apps
pytest --cov=tournament_hub
```

## 🗃️ Миграции

```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
alembic downgrade -1
```

## 🛡️ Безопасность

- секреты находятся только в переменных окружения;
- JWT access tokens и role claims;
- RBAC на уровне API;
- Redis подключён для TTL-кодов, событий и фоновых задач;
- модель неизменяемого audit log подготовлена для подключения к критичным операциям;
- входные данные валидируются Pydantic;
- Docker-контейнер работает не от root.

Подробнее: [SECURITY.md](SECURITY.md).

## 🗺️ Roadmap

- [x] FastAPI + PostgreSQL + Redis
- [x] Single Elimination + BYE
- [x] результат матча и ELO
- [x] Telegram/Discord MVP
- [x] Docker + CI
- [ ] Double Elimination
- [ ] Round Robin standings
- [ ] полноценный OAuth2 linking flow
- [ ] интерактивная визуальная сетка
- [ ] экспорт CSV/JSON/XLSX
- [ ] сезоны и расширенная статистика

## 🤝 Участие в разработке

Смотрите [CONTRIBUTING.md](CONTRIBUTING.md). Сообщения об уязвимостях принимаются по правилам из [SECURITY.md](SECURITY.md).

## 📄 Лицензия

Проект распространяется по лицензии [MIT](LICENSE).
