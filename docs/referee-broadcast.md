# Referee & Broadcast Center — v0.7

Tournament Hub v0.7 добавляет отдельный live-контур поверх Match Operations. Судья управляет временем матча, фиксирует инциденты и трансляцию, а зрители получают публичную страницу с серией и timeline.

## Роли и доступ

- `owner` и `organizer` могут назначать судью и выполнять все live-действия;
- `judge` может открыть консоль и изменять матч только после назначения на конкретный match;
- капитаны и игроки не получают доступ к судейским endpoint;
- публичный match center не требует авторизации и не возвращает внутренний `event_data`.

## Web-интерфейсы

После сборки frontend доступны две самостоятельные страницы:

```text
/referee.html?id=<MATCH_UUID>  # защищённая Referee Console
/match.html?id=<MATCH_UUID>    # публичный Live Match Center
```

Referee Console использует Discord OAuth2 session cookie, поддерживает:

- start / pause / resume / end;
- живой active-time clock без учёта пауз;
- notes, warnings, penalties и technical issues;
- broadcast platform, URL, язык, кастеров и featured status;
- просмотр map veto, карт и текущего счёта;
- назначение судьи организатором.

Public Match Center обновляется каждые 15 секунд и показывает:

- команды, check-in и счёт серии;
- расписание, BO1/BO3/BO5 и судью;
- карты и veto;
- публичный timeline;
- ссылку на трансляцию и broadcast metadata.

## API

### Назначение судьи

```http
PUT /api/v1/matches/{match_id}/referee
Authorization: Bearer <organizer-token>
Content-Type: application/json

{
  "referee_id": "00000000-0000-0000-0000-000000000000",
  "notes": "Main referee"
}
```

Назначаемый пользователь должен иметь роль `judge`, `organizer` или `owner`.

### Получение live-console

```http
GET /api/v1/matches/{match_id}/live-console
```

Ответ агрегирует турнир, match, названия команд, назначение судьи, live-session, broadcast, карты, veto и timeline.

### Управление lifecycle

```http
POST /api/v1/matches/{match_id}/live/start
POST /api/v1/matches/{match_id}/live/pause
POST /api/v1/matches/{match_id}/live/resume
POST /api/v1/matches/{match_id}/live/end
Content-Type: application/json

{"note": "Optional referee note"}
```

Допустимые переходы:

```text
not_started → live → paused → live → ended
                 └──────────────→ ended
```

Неверный переход возвращает `409`. Terminal match нельзя запустить повторно.

### Timeline

```http
POST /api/v1/matches/{match_id}/timeline
Content-Type: application/json

{
  "event_type": "technical_issue",
  "note": "Player disconnected",
  "event_data": {"team_slot": "a"}
}
```

Ручные lifecycle-события `start`, `pause`, `resume`, `end` запрещены: они создаются только state machine.

### Broadcast

```http
PUT /api/v1/matches/{match_id}/broadcast
Content-Type: application/json

{
  "platform": "twitch",
  "stream_url": "https://twitch.tv/example",
  "title": "Upper bracket final",
  "language": "ru",
  "caster_names": "Caster One, Caster Two",
  "status": "scheduled",
  "is_featured": true
}
```

При `start` broadcast автоматически переводится в `live`, при `end` — в `ended`.

### Публичный match center

```http
GET /api/v1/public/matches/{match_id}
```

### Live analytics

```http
GET /api/v1/tournaments/{tournament_id}/live-analytics
Authorization: Bearer <organizer-token>
```

Метрики:

- live / paused / ended sessions;
- средняя активная длительность;
- суммарное время пауз;
- no-show по истёкшему check-in deadline;
- количество переносов и технических результатов;
- warnings, penalties и technical issues;
- featured broadcasts.

## Хранение данных

Миграция `0006_referee_broadcast` создаёт:

- `match_referee_assignments`;
- `match_live_sessions`;
- `match_broadcasts`;
- `match_timeline_events`.

Live lifecycle не заменяет итоговый match result. Завершение live-session останавливает публичный таймер и broadcast, но результат серии по-прежнему фиксируется через покарточный или technical-result endpoint.
