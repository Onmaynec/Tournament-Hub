# Live Production event stream

Tournament Hub v0.8 отправляет события матча сразу в два канала:

- tournament channel для Organizer Console;
- match-specific public channel для Public Match Center и broadcast overlay.

Публичное подключение:

```text
ws://localhost/api/v1/public/matches/{match_id}/ws
```

Формат сообщения:

```json
{
  "event": "match.replay_marker.created",
  "payload": {
    "id": "00000000-0000-0000-0000-000000000000",
    "marker_id": "00000000-0000-0000-0000-000000000000"
  }
}
```

## Lifecycle events

```text
match.live.start
match.live.pause
match.live.resume
match.live.end
match.timeline.event
match.broadcast.updated
match.referee.assigned
```

## Production events

```text
match.crew.assigned
match.crew.removed
match.crew.handoff
match.replay_marker.created
match.sla.scanned
match.sla.acknowledged
match.sla.resolved
match.overlay.updated
```

## Client strategy

WebSocket event является сигналом перечитать безопасную read model через REST. Это сохраняет один источник истины и не заставляет frontend самостоятельно применять сложные частичные изменения.

Рекомендуемый алгоритм:

1. загрузить initial state через REST;
2. открыть match WebSocket;
3. на каждом событии выполнить debounced reload;
4. отправлять `ping` каждые 30 секунд;
5. при разрыве использовать exponential reconnect и периодический REST fallback.

## Privacy

Public WebSocket payload намеренно минимален. Он не включает:

- crew notes;
- audit details;
- private replay marker data;
- SLA resolution notes;
- Discord или OAuth credentials.
