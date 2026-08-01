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
