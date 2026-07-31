# 🗃️ База данных

Основные сущности MVP:

```mermaid
erDiagram
    USER ||--o{ USER_IDENTITY : has
    USER ||--o{ TEAM : captains
    TEAM ||--o{ TEAM_MEMBER : contains
    TOURNAMENT ||--o{ REGISTRATION : receives
    TEAM ||--o{ REGISTRATION : submits
    TOURNAMENT ||--o{ MATCH : contains
    MATCH ||--o{ MATCH_RESULT_SUBMISSION : receives
    MATCH ||--o| DISPUTE : may_open
```

Основные ID — UUID. Все временные значения хранятся с timezone. Для критических сущностей предусмотрено поле `version`, а изменения результатов должны сопровождаться audit log.

## Индексы

Индексируются статусы турниров и матчей, slug, внешние ключи и пары `tournament_id + round_number`.
