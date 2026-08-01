# 📨 Delivery Worker

Delivery worker обеспечивает асинхронную доставку уведомлений в Telegram, Discord и email.

## Outbox pattern

Событие сначала сохраняется в `notification_outbox`, а затем помещается в Redis. Поэтому результат матча или приглашение команды не зависит от доступности внешней платформы.

```mermaid
flowchart LR
    API --> OUTBOX[(PostgreSQL outbox)]
    API --> QUEUE[(Redis queue)]
    QUEUE --> WORKER[Delivery worker]
    WORKER --> TG[Telegram]
    WORKER --> DC[Discord DM]
    WORKER --> MAIL[SMTP]
    WORKER --> OUTBOX
```

## Статусы

| Статус | Значение |
|---|---|
| `pending` | событие ожидает обработки |
| `processing` | worker выполняет доставку |
| `retry` | временная ошибка, назначена следующая попытка |
| `delivered` | сообщение доставлено |
| `dead` | постоянная ошибка или исчерпан лимит попыток |

## Надёжность

- уникальный `idempotency_key` защищает от дублей;
- exponential backoff: 15, 30, 60, 120 секунд;
- число попыток настраивается через `DELIVERY_MAX_ATTEMPTS`;
- worker дополнительно сканирует БД, поэтому потеря Redis task не теряет outbox event;
- permanent errors не повторяются бесконечно;
- доступен ручной retry из organizer API;
- heartbeat сохраняется в Redis;
- Prometheus получает метрики успешных и неуспешных доставок.

## Пользовательские настройки

Перед постановкой в очередь учитываются:

- основной канал доставки;
- team updates;
- tournament updates;
- match reminders;
- dispute updates.

Если категория отключена, событие сохраняется с каналом `none` и не отправляется.

## API

```text
POST /api/v1/notifications/events
GET  /api/v1/notifications/outbox
POST /api/v1/notifications/outbox/{id}/retry
```

## SMTP

```dotenv
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=Tournament Hub <noreply@example.com>
```

Пароли и полный текст приватных сообщений не должны попадать в логи.
