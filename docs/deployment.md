# 🚀 Развёртывание

## Development

```bash
cp .env.example .env
docker compose up --build
```

## Production checklist

- заменить `APP_SECRET_KEY`;
- настроить HTTPS;
- убрать `--reload` у API;
- указать строгий `CORS_ORIGINS`;
- включить резервное копирование PostgreSQL;
- использовать managed Redis с паролем/TLS;
- ограничить права токенов Telegram и Discord;
- подключить сбор JSON-логов и метрик;
- настроить миграции до переключения трафика.

Боты запускаются профилем:

```bash
docker compose --profile bots up -d
```
