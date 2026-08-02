# Live Production Suite v0.8

Tournament Hub v0.8 расширяет Referee & Broadcast Center полноценным production-контуром для матчей в прямом эфире.

## Возможности

- несколько судей и production-ролей в одном матче;
- атомарная передача роли lead referee;
- replay/VOD markers по активному времени матча;
- SLA alerts для check-in, старта, длинных пауз и отсутствующей трансляции;
- match-specific WebSocket для публичных страниц;
- read-only broadcast overlay для OBS, vMix и браузерных источников;
- отдельная web-панель `/production.html?id=<MATCH_UUID>`.

## Crew roles

| Роль | Доступ |
|---|---|
| `lead_referee` | live lifecycle, incidents, markers, handoff |
| `assistant_referee` | production console и запись markers |
| `observer` | только чтение production console |
| `producer` | broadcast, replay markers и overlay |

Организатор добавляет crew через:

```http
PUT /api/v1/matches/{match_id}/crew/{user_id}
```

```json
{
  "role": "assistant_referee",
  "notes": "Tracks technical pauses and replay moments"
}
```

Пользователь должен иметь глобальную роль `judge`, `organizer` или `owner`.

## Lead referee handoff

Передачу может выполнить текущий lead referee или организатор:

```http
POST /api/v1/matches/{match_id}/crew/handoff
```

```json
{
  "to_user_id": "00000000-0000-0000-0000-000000000000",
  "note": "Shift change after map two"
}
```

Операция:

1. проверяет активное членство нового судьи в crew;
2. переводит предыдущего lead referee в `handed_off`;
3. назначает нового lead referee в совместимой таблице v0.7;
4. сохраняет историю handoff;
5. отправляет audit, timeline и WebSocket event.

Старые endpoints v0.7 продолжают работать, поскольку handoff обновляет `match_referee_assignments`.

## Replay и VOD markers

```http
POST /api/v1/matches/{match_id}/replay-markers
```

```json
{
  "marker_type": "highlight",
  "label": "Ace on final round",
  "offset_seconds": null,
  "map_number": 2,
  "is_public": true,
  "marker_data": {
    "player": "nickname"
  }
}
```

Когда `offset_seconds` равен `null`, сервер использует текущий активный таймер матча. Завершённые и текущие паузы не входят в таймкод.

Допустимые типы:

- `highlight`;
- `review`;
- `penalty`;
- `technical`;
- `map_start`;
- `map_end`.

Публичные markers доступны по endpoint:

```http
GET /api/v1/public/matches/{match_id}/replay-markers
```

## SLA scan и escalation

```http
POST /api/v1/matches/{match_id}/sla/scan
```

Пороговые значения можно передать в секундах:

```json
{
  "check_in_grace_seconds": 300,
  "start_delay_seconds": 600,
  "long_pause_seconds": 300,
  "broadcast_offline_seconds": 120
}
```

Проверяются условия:

| Alert | Условие |
|---|---|
| `check_in` | одна из команд не прошла check-in после grace period |
| `start_delay` | матч не стартовал после назначенного времени |
| `long_pause` | текущая пауза превысила лимит |
| `broadcast_offline` | матч live, но broadcast не имеет статус `live` |

Severity повышается автоматически при превышении порога в 2 и 4 раза. Повторный scan обновляет существующий alert вместо создания дубликата. Исчезнувшие условия автоматически переводятся в `resolved`.

```http
POST /api/v1/sla-alerts/{alert_id}/acknowledge
POST /api/v1/sla-alerts/{alert_id}/resolve
GET  /api/v1/tournaments/{tournament_id}/sla-alerts
```

## Public WebSocket

Публичный match channel:

```text
ws://localhost/api/v1/public/matches/{match_id}/ws
```

Он получает все существующие v0.7 match events и новые production events. Payload не содержит приватные crew notes, audit details или marker data.

Клиент может отправлять строку `ping`; сервер отвечает событием `pong`.

## Broadcast overlay

Конфигурация создаётся через:

```http
PUT /api/v1/matches/{match_id}/overlay
```

```json
{
  "slug": "grand-final-main",
  "title": "Grand Final",
  "subtitle": "Best of five",
  "theme": "transparent",
  "show_score": true,
  "show_timer": true,
  "show_timeline": true,
  "sponsor_text": "Presented by Tournament Hub"
}
```

Публичные endpoints:

```http
GET /api/v1/public/matches/{match_id}/overlay
GET /api/v1/public/overlays/{slug}
```

Готовая browser-source страница:

```text
/overlay.html?slug=grand-final-main
```

Темы: `transparent`, `dark`, `light`.

## Web pages

```text
/production.html?id=<MATCH_UUID>  # crew, markers, SLA, overlay
/referee.html?id=<MATCH_UUID>     # live lifecycle и incidents
/match.html?id=<MATCH_UUID>       # публичный live match с WebSocket
/overlay.html?slug=<SLUG>         # OBS/vMix browser source
```

## Безопасность

- crew назначает только `owner` или `organizer`;
- observer не может выполнять write-actions;
- handoff выполняет только lead referee или организатор;
- replay marker нельзя поставить дальше текущего live clock более чем на 5 секунд;
- public endpoints показывают только markers с `is_public=true`;
- overlay не содержит UUID авторов, SLA и внутренних crew notes;
- все критичные действия фиксируются в audit log.

## Миграция

```bash
alembic upgrade head
```

Миграция `0007_live_production` создаёт:

- `match_crew_members`;
- `match_crew_handoffs`;
- `match_replay_markers`;
- `match_sla_alerts`;
- `match_broadcast_overlays`.

Для PostgreSQL миграция также безопасно добавляет production event types в существующий enum timeline.
