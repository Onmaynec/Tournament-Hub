# 🧪 Match Operations: API examples

Примеры ниже используют bearer token организатора и UUID из Tournament Hub.

```bash
export API=http://localhost:8000/api/v1
export TOKEN='replace-me'
export TOURNAMENT_ID='00000000-0000-0000-0000-000000000000'
export MATCH_ID='00000000-0000-0000-0000-000000000000'
export TEAM_A_ID='00000000-0000-0000-0000-000000000000'
```

## Настроить BO3 и map pool

```bash
curl -X PUT "$API/tournaments/$TOURNAMENT_ID/map-pool" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "default_series_format": "bo3",
    "maps": ["Mirage", "Inferno", "Nuke", "Ancient", "Anubis", "Dust II", "Train"]
  }'
```

## Назначить матч

```bash
curl -X PUT "$API/matches/$MATCH_ID/schedule" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "scheduled_at": "2026-08-15T18:00:00Z",
    "series_format": "bo3",
    "check_in_window_minutes": 30,
    "check_in_grace_minutes": 10
  }'
```

## Check-in команды

```bash
curl -X POST "$API/matches/$MATCH_ID/check-in" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"team_id\": \"$TEAM_A_ID\"}"
```

## Выполнить действие veto

Сервер определяет, является текущее действие pick или ban, и проверяет очередь команды.

```bash
curl -X POST "$API/matches/$MATCH_ID/veto" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"team_id\": \"$TEAM_A_ID\", \"map_name\": \"Mirage\"}"
```

## Записать результат карты

```bash
curl -X POST "$API/matches/$MATCH_ID/maps/1/result" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"score_a": 13, "score_b": 9}'
```

После второй победы в BO3 серия автоматически закрывается, победитель продвигается по сетке, ELO обновляется, участники получают уведомление, а Discord room архивируется.

## Запросить перенос

```bash
curl -X POST "$API/matches/$MATCH_ID/reschedule-requests" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{
    \"requested_by_team_id\": \"$TEAM_A_ID\",
    \"proposed_at\": \"2026-08-16T18:00:00Z\",
    \"reason\": \"Конфликт с официальным матчем лиги\"
  }"
```

## Выдать техническую победу

```bash
curl -X POST "$API/matches/$MATCH_ID/technical-result" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{
    \"winner_id\": \"$TEAM_A_ID\",
    \"score_a\": 1,
    \"score_b\": 0,
    \"reason\": \"Соперник не прошёл check-in до дедлайна\"
  }"
```

Технический результат продвигает победителя, но не изменяет ELO.

## Скачать календарь

```bash
curl -L "$API/tournaments/$TOURNAMENT_ID/calendar.ics" \
  -o tournament-matches.ics
```

Файл можно импортировать в Google Calendar, Apple Calendar или Outlook.
