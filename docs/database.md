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
2. `0002_competition_formats` — форматы v0.2, сезоны и rating history.

Миграция v0.2 использует `checkfirst`, поэтому безопасна для новой установки, где первоначальная схема создаётся из актуальной metadata.
