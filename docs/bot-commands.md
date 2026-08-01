# 🤖 Команды ботов

Боты являются клиентами общего REST API и не содержат бизнес-логику сеток или рейтинга.

## Telegram

### `/start`

Показывает приветствие и клавиатуру.

### `/tournaments`

Возвращает список турниров, формат, статус и UUID.

### `/bracket <tournament_id>`

Показывает до 25 матчей:

- номер;
- стадию;
- раунд;
- участников;
- счёт;
- статус.

### `/standings <tournament_id>`

Показывает место, название, очки и статистику В-Н-П.

### `/rating`

Показывает глобальный ELO leaderboard.

## Discord

### `/tournament_list`

Embed со списком турниров и UUID.

### `/tournament_bracket tournament_id:<UUID>`

Ephemeral embed с сеткой.

### `/tournament_standings tournament_id:<UUID>`

Ephemeral standings.

### `/rating`

Глобальный рейтинг команд.

## Ошибки

- некорректный UUID отклоняется до запроса;
- пустая сетка отображается понятным сообщением;
- HTTP-ошибки не скрываются и попадают в лог процесса;
- приватные Discord-ответы используют `ephemeral=True`.
