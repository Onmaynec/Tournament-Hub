# Referee & Broadcast API examples

Замените переменные на реальные значения:

```bash
export API=http://localhost/api/v1
export TOKEN='<organizer-or-referee-jwt>'
export MATCH_ID='<match-uuid>'
export TOURNAMENT_ID='<tournament-uuid>'
```

## Назначить судью

```bash
curl -X PUT "$API/matches/$MATCH_ID/referee" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "referee_id": "00000000-0000-0000-0000-000000000000",
    "notes": "Main referee"
  }'
```

## Открыть live snapshot

```bash
curl "$API/matches/$MATCH_ID/live-console" \
  -H "Authorization: Bearer $TOKEN"
```

## Запустить и поставить матч на паузу

```bash
curl -X POST "$API/matches/$MATCH_ID/live/start" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"note":"Both teams are ready"}'

curl -X POST "$API/matches/$MATCH_ID/live/pause" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"note":"Technical pause"}'
```

## Возобновить и завершить live-session

```bash
curl -X POST "$API/matches/$MATCH_ID/live/resume" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"note":"Issue resolved"}'

curl -X POST "$API/matches/$MATCH_ID/live/end" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"note":"Broadcast finished"}'
```

Live-session не заменяет match result: итог серии фиксируется через map result или technical result.

## Зафиксировать incident

```bash
curl -X POST "$API/matches/$MATCH_ID/timeline" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "event_type":"warning",
    "note":"First warning for late reconnect",
    "event_data":{"team_slot":"b","rule":"4.2"}
  }'
```

## Настроить трансляцию

```bash
curl -X PUT "$API/matches/$MATCH_ID/broadcast" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "platform":"twitch",
    "stream_url":"https://twitch.tv/example",
    "title":"Upper bracket final",
    "language":"ru",
    "caster_names":"Caster One, Caster Two",
    "status":"scheduled",
    "is_featured":true
  }'
```

## Публичный match center

```bash
curl "$API/public/matches/$MATCH_ID"
```

Web-страницы:

```text
http://localhost/referee.html?id=<MATCH_UUID>
http://localhost/match.html?id=<MATCH_UUID>
```

## Аналитика live-операций

```bash
curl "$API/tournaments/$TOURNAMENT_ID/live-analytics" \
  -H "Authorization: Bearer $TOKEN"
```
