# Live Production API examples

Переменные:

```bash
export BASE_URL=http://localhost
export MATCH_ID=00000000-0000-0000-0000-000000000000
export USER_ID=00000000-0000-0000-0000-000000000000
export TOKEN=replace-me
```

## Добавить assistant referee

```bash
curl -X PUT "$BASE_URL/api/v1/matches/$MATCH_ID/crew/$USER_ID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"role":"assistant_referee","notes":"Replay and incident tracking"}'
```

## Выполнить handoff

```bash
curl -X POST "$BASE_URL/api/v1/matches/$MATCH_ID/crew/handoff" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"to_user_id\":\"$USER_ID\",\"note\":\"Shift change\"}"
```

## Создать marker на текущем таймере

```bash
curl -X POST "$BASE_URL/api/v1/matches/$MATCH_ID/replay-markers" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "marker_type":"highlight",
    "label":"Clutch round",
    "offset_seconds":null,
    "map_number":1,
    "is_public":true,
    "marker_data":{}
  }'
```

## Проверить SLA

```bash
curl -X POST "$BASE_URL/api/v1/matches/$MATCH_ID/sla/scan" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

## Настроить overlay

```bash
curl -X PUT "$BASE_URL/api/v1/matches/$MATCH_ID/overlay" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "slug":"grand-final-main",
    "title":"Grand Final",
    "subtitle":"BO5",
    "theme":"transparent",
    "show_score":true,
    "show_timer":true,
    "show_timeline":true,
    "sponsor_text":"Tournament Hub"
  }'
```

Browser source:

```text
http://localhost/overlay.html?slug=grand-final-main
```

## Public WebSocket

```javascript
const socket = new WebSocket(
  `ws://${location.host}/api/v1/public/matches/${matchId}/ws`,
);

socket.addEventListener("message", ({ data }) => {
  const event = JSON.parse(data);
  console.log(event.event, event.payload);
});
```
