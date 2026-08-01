# 🗃️ База данных

Tournament Hub использует SQLAlchemy 2.0 async и PostgreSQL. Для локальных unit-сценариев допускается SQLite, production-конфигурация использует только PostgreSQL.

## Основные сущности

```mermaid
erDiagram
    USER ||--o{ TEAM : captains
    TEAM ||--o{ REGISTRATION : submits
    SEASON ||--o{ TOURNAMENT : contains
    TOURNAMENT ||--o{ REGISTRATION : accepts
    TOURNAMENT ||--o{ MATCH : schedules
    MATCH ||--o{ MATCH_RESULT_SUBMISSION : receives
    MATCH ||--o| DISPUTE : opens
    MATCH ||--o{ RATING_HISTORY : changes
    TEAM ||--o{ RATING_HISTORY : owns
```

## Новые таблицы v0.2

### `seasons`

- `id` UUID;
- `name`;
- `game`;
- `status`;
- `starts_at`;
- `ends_at`;
- timestamps.

Уникальность: `(game, name)`.

### `rating_history`

- команда и соперник;
- турнир и матч;
- сезон;
- старый рейтинг;
- новый рейтинг;
- delta;
- время изменения.

Для одного завершённого матча создаются две записи — по одной для каждой команды.

## Изменения `tournaments`

Добавлен `season_id` с `ON DELETE SET NULL`.

## Изменения `matches`

Добавлены:

- `bracket_stage`;
- `loser_next_match_number`;
- `loser_next_slot`;
- индекс `(tournament_id, bracket_stage, round_number)`.

`bracket_stage` принимает:

```text
winners
losers
grand_final
reset_final
round_robin
```

## Миграции

```bash
alembic upgrade head
```

Порядок:

1. `0001_initial` — базовая схема;
2. `0002_competition_formats` — форматы v0.2, сезоны и rating history;
3. `0003_identity_and_teams` — identities, приглашения, роли ростера и уведомления.

Миграция v0.2 использует `checkfirst`, поэтому безопасна для новой установки, где первоначальная схема создаётся из актуальной metadata.

## Таблицы v0.3

### `user_identities`

Добавлена уникальность `user_id + platform`. Глобальная уникальность `platform + external_id` предотвращает привязку одного Discord или Telegram аккаунта к двум пользователям.

### `team_invitations`

Хранит token, team, invited user, creator, role, status и `expires_at`. Индекс `team_id + status` ускоряет очередь активных приглашений.

### `notification_preferences`

Одна запись на пользователя. Содержит основной канал и флаги категорий уведомлений.

### `teams` и `team_members`

В `teams` добавлены `max_members`, `max_substitutes` и `roster_locked_at`. В `team_members` добавлена enum-роль состава.

## Миграция 0004 — Discord Automation

### `discord_guild_configs`

Настройка Discord-сервера на уровне турнира: guild, category, четыре управляемые роли, режим архивирования и флаг активности.

### `discord_match_rooms`

Идемпотентное соответствие `match_id → channel_id`. Статусы: pending, active, archived и failed. `match_id` уникален, поэтому повторная синхронизация не создаёт вторую комнату.

### `refresh_sessions`

Хранит только SHA-256 hash refresh token, срок действия, время отзыва, user-agent и IP. При обновлении старая запись получает `revoked_at`.

### `notification_outbox`

Содержит канал, тип события, JSON payload, уникальный idempotency key, попытки, следующую дату retry, последнюю ошибку и время успешной доставки.
