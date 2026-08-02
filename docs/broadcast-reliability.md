# Broadcast Reliability & Post-Match Reports

Tournament Hub v0.9 добавляет отказоустойчивый production-контур поверх Live Production Suite.

## Возможности

### Автоматический SLA scheduler

Delivery worker выполняет SLA scan с Redis-lock. Несколько worker-инстансов могут работать параллельно, но только один из них запускает скан в каждом интервале.

Проверяются:

- просроченный match check-in;
- задержка старта;
- слишком длинная пауза;
- live match без активной трансляции.

Повторный scan обновляет существующий alert, а исчезнувшее нарушение автоматически переводится в `resolved`.

Настройки:

```dotenv
SLA_SCHEDULER_ENABLED=true
SLA_SCHEDULER_INTERVAL_SECONDS=30
SLA_CHECK_IN_GRACE_SECONDS=300
SLA_START_DELAY_SECONDS=600
SLA_LONG_PAUSE_SECONDS=300
SLA_BROADCAST_OFFLINE_SECONDS=120
```

Метрики worker:

```text
tournament_hub_sla_scans_total
tournament_hub_sla_opened_total
tournament_hub_sla_resolved_total
tournament_hub_sla_last_scan_timestamp
```

### Multi-destination broadcast

У одного матча может быть несколько направлений трансляции:

- primary;
- standby;
- degraded;
- failed;
- ended.

Destination содержит platform, URL, priority, health score и failure counter. При отказе primary можно запустить автоматический или ручной failover. Активное направление синхронизируется с legacy `MatchBroadcast`, поэтому v0.7/v0.8 клиенты продолжают работать.

### VOD provider sync

Provider-neutral API принимает метаданные Twitch, YouTube, Kick, VK или custom VOD:

- provider video ID;
- URL;
- длительность;
- sync status;
- provider metadata.

Tournament Hub не хранит OAuth-токены провайдера в VOD-модели. Внешний adapter или webhook передаёт только безопасную metadata/read model.

### Clip export

Clip job создаётся из replay marker и синхронизированного VOD. Сервер вычисляет безопасное окно с pre-roll и post-roll, не выходя за границы записи.

Provider adapter обновляет job до `processing`, `ready` или `failed` и сохраняет готовый clip URL.

### Branded overlay templates

Организатор создаёт безопасные design-token templates:

- transparent, dark или light theme;
- scorebar, compact или lower-third layout;
- primary, accent и text colors;
- logo URL;
- sponsor text.

Произвольный CSS не принимается. Template привязывается к матчу и отдается публичному overlay endpoint без внутренних crew/SLA данных.

### Post-match production report

После окончания live session можно создать версионируемый отчёт. Он содержит:

- active duration и pause duration;
- incidents и SLA alerts;
- crew members и handoffs;
- replay markers;
- destinations и failures;
- VOD assets;
- ready/failed clips;
- production grade A–F;
- детерминированный incident summary.

Отчёт не использует AI или внешние аналитические сервисы.

## Web UI

```text
/reliability.html?id=<MATCH_UUID>
```

Страница объединяет destination health, failover, VOD sync, clip jobs, overlay templates и production report.

## API

```text
GET  /api/v1/matches/{id}/reliability-console
POST /api/v1/matches/{id}/broadcast-destinations
PUT  /api/v1/broadcast-destinations/{id}/health
POST /api/v1/matches/{id}/broadcast-failover

GET  /api/v1/matches/{id}/vod-assets
POST /api/v1/matches/{id}/vod-assets/sync
POST /api/v1/matches/{id}/clip-exports
PUT  /api/v1/clip-exports/{id}

GET  /api/v1/tournaments/{id}/overlay-templates
POST /api/v1/tournaments/{id}/overlay-templates
PUT  /api/v1/matches/{id}/overlay-template
GET  /api/v1/public/overlays/{slug}/render

POST /api/v1/matches/{id}/production-report
GET  /api/v1/matches/{id}/production-report
```

## RBAC

- owner/organizer: полный доступ;
- lead referee, assistant referee и producer: write-действия матча;
- observer: read-only reliability console;
- public overlay: только безопасная branded read model.

Все failover, VOD, clip, template binding и report действия пишутся в audit log и tournament WebSocket.

## Миграция

```bash
alembic upgrade head
# 0007_live_production -> 0008_broadcast_reliability
```
