# 🧱 Архитектура Tournament Hub

## Цели

Система объединяет Telegram, Discord и веб-панель вокруг одного API и одной базы данных. Любое действие проходит через application service, поэтому поведение одинаково на всех платформах.

```mermaid
sequenceDiagram
    participant U as Пользователь
    participant B as Telegram/Discord
    participant A as FastAPI
    participant D as PostgreSQL
    participant R as Redis
    participant W as Worker

    U->>B: Отправляет результат
    B->>A: POST /matches/{id}/results
    A->>D: Сохраняет submission
    A->>A: Сверяет результаты
    A->>D: Завершает матч и обновляет ELO
    A->>R: Публикует событие
    R->>W: Очередь уведомлений
    W-->>B: Уведомление участникам
```

## Слои

- **Domain**: перечисления, исключения и чистые алгоритмы сеток.
- **Application**: ELO, переходы состояний и orchestration.
- **Infrastructure**: SQLAlchemy, Redis, JWT, конфигурация.
- **Presentation**: FastAPI, aiogram, discord.py и React.

## Масштабирование

API остаётся stateless. WebSocket-публикацию в production следует вынести в Redis Pub/Sub, а worker масштабировать горизонтально с идемпотентными задачами.
