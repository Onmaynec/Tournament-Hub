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

## Миграции v0.2

```bash
docker compose exec api alembic upgrade head
```

Проверьте текущую ревизию:

```bash
docker compose exec api alembic current
```

Ожидаемая ревизия:

```text
0002_competition_formats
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

## Обновление с v0.1

```bash
git pull
docker compose build
docker compose run --rm api alembic upgrade head
docker compose up -d
```

Миграция добавляет новые поля без удаления данных v0.1.
