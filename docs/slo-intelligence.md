# Tournament Hub v0.11 — SLO Intelligence

SLO Intelligence превращает текущие reliability-сигналы Tournament Hub в историческую модель качества production-контура. Worker периодически сохраняет snapshot активных турниров, API агрегирует выбранное окно, а отдельная web-консоль показывает error budget, burn rate и тренд.

## Что измеряется

Каждый snapshot содержит:

- количество operational и live-матчей;
- число live-матчей, у которых есть здоровое broadcast-направление;
- покрытие матчей как минимум двумя enabled destinations;
- количество матчей с двумя здоровыми destinations, готовыми к failover;
- healthy, degraded и failed destinations;
- открытые и critical SLA alerts;
- availability, redundancy coverage, failover readiness и итоговый health score.

Terminal-матчи (`completed`, `technical_win`, `cancelled`) в operational denominator не входят.

## Формулы

### Availability

```text
available live matches / live matches × 100
```

Когда live-матчей нет, availability считается равной 100%, потому что в окне отсутствует активный production-трафик.

### Redundancy coverage

```text
operational matches with >= 2 enabled destinations / operational matches × 100
```

### Failover readiness

```text
operational matches with >= 2 healthy destinations / operational matches × 100
```

Destination считается healthy, когда он enabled, находится в `live` или `standby` и имеет `health_score >= 70`.

### Health score

Health score — взвешенная композиция:

```text
availability × 0.50
+ redundancy × 0.25
+ failover readiness × 0.25
- SLA/failure penalty
```

Значение ограничено диапазоном 0–100.

### Error budget и burn rate

По умолчанию availability target равен `99.5%`. Допустимый error budget составляет `0.5%`.

```text
burn rate = max(0, target - observed availability) / (100 - target)
```

- `< 0.5×` — budget расходуется медленно;
- `0.5×–1×` — состояние `at_risk`;
- `>= 1×` — budget исчерпан, состояние `breached`.

Critical SLA alert также немедленно переводит окно в `breached`.

## Scheduler

Snapshot scheduler работает внутри delivery worker и использует отдельный Redis lock, поэтому несколько worker-инстансов не создают дубликаты одного цикла.

```dotenv
SLO_SNAPSHOT_ENABLED=true
SLO_SNAPSHOT_INTERVAL_SECONDS=300
SLO_SNAPSHOT_RETENTION_DAYS=90
```

Scheduler:

1. выбирает турниры со статусом `active`;
2. собирает snapshot каждого турнира;
3. удаляет snapshots старше retention window;
4. фиксирует результат цикла в Redis;
5. обновляет Prometheus metrics.

Redis status key:

```text
tournament-hub:slo-snapshot:last-result
```

Prometheus metrics:

```text
tournament_hub_slo_snapshots_total
tournament_hub_slo_snapshots_pruned_total
tournament_hub_slo_last_snapshot_timestamp
```

## API

### Создать snapshot вручную

```http
POST /api/v1/tournaments/{tournament_id}/reliability-snapshots
```

Доступ: owner или organizer конкретного турнира. Действие записывается в audit log.

### Получить SLO dashboard

```http
GET /api/v1/tournaments/{tournament_id}/slo-dashboard
```

Query parameters:

- `window_hours` — 1–720, default 24;
- `availability_target` — 90–100, default 99.5;
- `redundancy_target` — 0–100, default 90;
- `failover_target` — 0–100, default 90;
- `limit` — максимум snapshots в ответе, 1–2000.

Ответ содержит targets, агрегированный summary и time-series snapshots.

## Web console

```text
/slo.html?id=<TOURNAMENT_UUID>
```

Консоль поддерживает окна 24 часа, 7 и 30 дней, изменение targets, ручной snapshot, health chart и последние operational facts.

## Хранение и безопасность

- таблица: `tournament_reliability_snapshots`;
- миграция: `0010_slo_intelligence`;
- snapshots удаляются каскадно вместе с турниром;
- API требует organizer-level access;
- organizer может читать только собственный турнир, owner имеет глобальный доступ;
- snapshot не содержит stream URLs, credentials, crew notes или provider payload;
- manual capture фиксируется в audit log.

## Проверка

```bash
python -m compileall -q src apps tests migrations
ruff check .
mypy src apps
alembic upgrade head
pytest tests/test_slo.py

cd apps/frontend
npm run build
```
