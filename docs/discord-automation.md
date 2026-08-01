# 🎮 Discord Automation

Tournament Hub v0.4 управляет инфраструктурой турнира внутри существующего Discord-сервера. Бот не создаёт новые серверы и не требует права `Administrator`.

## 🧱 Компоненты

```mermaid
flowchart LR
    API[FastAPI] --> Q[(Redis automation queue)]
    Q --> BOT[Discord bot consumer]
    BOT --> GUILD[Discord Guild]
    BOT --> API
    API --> DB[(PostgreSQL)]
```

- `DiscordGuildConfig` хранит сервер, категорию, роли и политику завершения комнат.
- `DiscordMatchRoom` связывает матч с созданным Discord-каналом.
- API формирует room plan и role plan, но не вызывает Discord API напрямую.
- Discord-бот читает задачи из Redis и выполняет действия с guild resources.
- Все изменения записываются в `audit_logs`.

## ⚙️ Первичная настройка

На сервере Discord выполните:

```text
/discord_configure tournament_id:<UUID>
```

Команда создаёт:

- категорию турнира;
- роль `Tournament Player`;
- роль `Tournament Referee`;
- роль `Tournament Finalist`;
- роль `Tournament Champion`.

Боту необходимы разрешения:

- View Channels;
- Manage Channels;
- Manage Roles;
- Send Messages;
- Manage Messages;
- Read Message History.

Роль бота должна находиться выше ролей, которыми он управляет.

## ⚔️ Match-room lifecycle

При генерации сетки API ставит задачи `create_room` для матчей с двумя известными участниками. Канал получает:

- закрытый доступ для игроков обеих команд;
- доступ судей и организаторов;
- карточку матча;
- кнопки готовности, отправки результата и вызова судьи;
- topic с UUID матча.

Повторный запуск не создаёт дубликат: API возвращает `existing_channel_id`, а бот переиспользует существующую комнату.

После подтверждения результата создаётся задача `archive_room`.

| `archive_mode` | Поведение |
|---|---|
| `archive` | канал переименовывается и закрывается |
| `delete` | канал удаляется |
| `keep` | канал остаётся без изменений |

## 🎖️ Синхронизация ролей

```text
/discord_sync tournament_id:<UUID>
```

Синхронизация назначает роли только пользователям со связанной Discord identity:

- participant — участники одобренных регистраций;
- referee — owner, organizer и judge;
- finalist — обе команды решающего финала;
- champion — победитель решающего финала.

Операция идемпотентна: уже назначенная роль повторно не добавляется.

## 🔌 API

```text
GET  /api/v1/tournaments/{id}/discord
PUT  /api/v1/tournaments/{id}/discord
POST /api/v1/tournaments/{id}/discord/sync

GET  /api/v1/integrations/discord/tasks/next
GET  /api/v1/integrations/discord/matches/{id}/room-plan
PUT  /api/v1/integrations/discord/matches/{id}/room
GET  /api/v1/integrations/discord/tournaments/{id}/role-plan
```

Интеграционные endpoints требуют `X-Bot-Service-Token`.

## 🛡️ Ошибки

- отсутствие прав Discord не завершает матч и не откатывает результат;
- ошибка хранится в `DiscordMatchRoom.last_error`;
- повторный `/discord_sync` безопасен;
- отсутствующая Discord identity просто исключается из role/room plan;
- бот никогда не изменяет роли выше собственной роли.
