# 🤖 Команды ботов

Боты остаются тонкими клиентами общего REST API. Для интеграционных запросов используется `X-Bot-Service-Token`.

## Telegram

| Команда | Назначение |
|---|---|
| `/start` | главное меню |
| `/profile` | создать или показать единый профиль |
| `/link discord` | получить одноразовый код для Discord |
| `/link <код>` | подтвердить код, созданный Discord |
| `/unlink discord` | удалить Discord identity |
| `/tournaments` | список турниров |
| `/bracket <UUID>` | до 25 матчей сетки |
| `/standings <UUID>` | таблица Round Robin |
| `/rating` | глобальный ELO leaderboard |

## Discord

| Slash-команда | Назначение |
|---|---|
| `/profile` | единый профиль |
| `/link code:<КОД>` | подтвердить код из Telegram |
| `/link_telegram` | создать код для Telegram |
| `/unlink_telegram` | удалить Telegram identity |
| `/tournament_list` | список турниров |
| `/tournament_bracket` | ephemeral сетка |
| `/tournament_standings` | ephemeral standings |
| `/rating` | глобальный рейтинг |

## Связывание Telegram → Discord

1. В Telegram: `/link discord`.
2. Скопировать восьмизначный код.
3. В Discord: `/link code:<КОД>`.
4. Получить подтверждение на второй платформе.

## Ошибки

- истёкший или использованный код отклоняется;
- identity другого пользователя не перехватывается;
- удалить последний способ входа нельзя;
- UUID турнира проверяется до API-запроса;
- Discord-ответы с персональными данными используют `ephemeral=True`.

## Команды v0.4

### Telegram FSM

| Команда | Назначение |
|---|---|
| `/team_create` | пошагово создать команду |
| `/tournament_create` | пошагово создать турнир с проверкой organizer role |
| `/cancel` | отменить и удалить FSM state |

FSM state и data хранятся в Redis с TTL 20 минут. Финальный запрос проходит через общие Pydantic-схемы API.

### Discord Automation

| Команда | Назначение |
|---|---|
| `/discord_configure tournament_id:` | создать категорию и четыре турнирные роли |
| `/discord_sync tournament_id:` | поставить комнаты и роли в Redis-очередь |
| `/team_create` | открыть Discord Modal команды |
| `/tournament_create tournament_format:` | выбрать формат и открыть Modal турнира |

Административные команды используют `Manage Guild`. Личные ответы и ошибки отправляются ephemeral.
