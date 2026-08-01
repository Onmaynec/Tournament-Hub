# 🗓️ Сезоны и экспорт

## Сезоны

Сезон объединяет турниры одной игры и хранит временной интервал.

### Создание

```http
POST /api/v1/seasons
Authorization: Bearer <organizer-token>
Content-Type: application/json

{
  "name": "CS2 Summer 2026",
  "game": "Counter-Strike 2",
  "starts_at": "2026-06-01T00:00:00Z",
  "ends_at": "2026-08-31T23:59:59Z"
}
```

### Состояния

```text
draft → active → completed
```

### Leaderboard

```http
GET /api/v1/seasons/{season_id}/leaderboard
```

Таблица сортируется по суммарному изменению ELO в матчах сезона.

## Экспорт

Endpoint требует роль организатора:

```http
GET /api/v1/tournaments/{tournament_id}/export?format=xlsx
```

### CSV

- UTF-8 BOM для корректного открытия в Excel;
- одна строка на матч;
- фиксированный набор колонок.

### JSON

- метаданные турнира;
- регистрации;
- матчи;
- UUID, seed, check-in, счёт и статусы.

### XLSX

Книга содержит:

- лист `Матчи`;
- лист `Турнир`;
- закреплённую строку заголовка;
- автофильтр.
