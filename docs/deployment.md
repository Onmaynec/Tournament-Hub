# 🚀 Развёртывание Tournament Hub

## Docker Compose

```bash
cp .env.example .env
docker compose up --build -d
```

Основной профиль запускает:

- PostgreSQL;
- Redis;
- FastAPI;
- worker;
- scheduler;
- React frontend;
- внешний Nginx.

Боты подключаются отдельным профилем:

```bash
docker compose --profile bots up --build -d
```

## Миграции v0.3

```bash
docker compose exec api alembic upgrade head
```

Проверьте текущую ревизию:

```bash
docker compose exec api alembic current
```

Ожидаемая ревизия:

```text
0003_identity_and_teams
```

## Публичные страницы

Frontend Nginx использует SPA fallback:

```nginx
try_files $uri $uri/ /index.html;
```

Поэтому URL вида `/tournaments/cs2-summer-cup-2026` можно открывать напрямую и обновлять без ошибки 404.

## Health checks

```bash
curl http://localhost/health
curl http://localhost/ready
curl http://localhost/metrics
```

## Production checklist

- замените `APP_SECRET_KEY`;
- используйте отдельного пользователя PostgreSQL;
- включите TLS на внешнем reverse proxy;
- ограничьте `CORS_ORIGINS`;
- не публикуйте `.env`;
- настройте резервные копии PostgreSQL;
- задайте retention для экспортов и загруженных доказательств;
- включите централизованные JSON-логи;
- проверьте права Discord-бота до включения match rooms;
- выполните миграции до переключения трафика.

## Обновление с предыдущей версии

```bash
git pull
docker compose build
docker compose run --rm api alembic upgrade head
docker compose up -d
```

Миграции добавляют новые поля без удаления существующих турнирных данных.

## Секрет интеграции ботов

Сгенерируйте отдельное значение:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Запишите его как `BOT_SERVICE_TOKEN` во всех сервисах API, Telegram и Discord. `LINK_CODE_TTL_SECONDS` по умолчанию равен `600`. Redis обязателен для production linking, поскольку гарантирует TTL и атомарный `GETDEL`.

## Discord OAuth2 и Automation

В Discord Developer Portal добавьте callback, совпадающий с `DISCORD_REDIRECT_URI`, и включите Server Members Intent для синхронизации ролей.

```dotenv
DISCORD_CLIENT_ID=
DISCORD_CLIENT_SECRET=
DISCORD_REDIRECT_URI=https://example.com/api/v1/auth/discord/callback
OAUTH_ALLOWED_REDIRECTS=https://example.com
AUTH_COOKIE_SECURE=true
BOT_SERVICE_TOKEN=long-random-secret
```

Боту выдаются только необходимые права Manage Channels, Manage Roles, Send Messages и Read Message History. Роль бота должна быть выше управляемых турнирных ролей.

## Delivery worker

Worker запускается обычным сервисом Docker Compose. Для email заполните SMTP-переменные. При горизонтальном масштабировании PostgreSQL `FOR UPDATE SKIP LOCKED` не позволяет двум worker одновременно захватить одну outbox-запись.

После обновления выполните:

```bash
docker compose build
docker compose run --rm migrate alembic upgrade head
docker compose up -d
```
