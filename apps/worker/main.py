from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

from prometheus_client import Counter, Gauge
from redis.asyncio import Redis
from sqlalchemy import or_, select

from tournament_hub.application.delivery import DeliveryEnvelope, RetryPolicy
from tournament_hub.application.production import SlaPolicy
from tournament_hub.domain.enums import DeliveryStatus, NotificationChannel
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import SessionFactory
from tournament_hub.infrastructure.delivery import (
    NotificationQueue,
    PermanentDeliveryError,
    deliver,
)
from tournament_hub.infrastructure.models import NotificationOutbox
from tournament_hub.infrastructure.reliability import scan_sla_matches
from tournament_hub.infrastructure.slo import (
    capture_active_tournament_snapshots,
    prune_slo_snapshots,
)

settings = get_settings()
policy = RetryPolicy(max_attempts=settings.delivery_max_attempts)
sla_policy = SlaPolicy(
    check_in_grace_seconds=settings.sla_check_in_grace_seconds,
    start_delay_seconds=settings.sla_start_delay_seconds,
    long_pause_seconds=settings.sla_long_pause_seconds,
    broadcast_offline_seconds=settings.sla_broadcast_offline_seconds,
)
delivered_total = Counter("tournament_hub_delivery_total", "Delivered notifications", ["channel"])
failed_total = Counter("tournament_hub_delivery_failures_total", "Delivery failures", ["channel"])
queue_depth = Gauge("tournament_hub_delivery_queue_depth", "Redis delivery queue depth")
sla_scans_total = Counter("tournament_hub_sla_scans_total", "Automatic SLA scans")
sla_opened_total = Counter("tournament_hub_sla_opened_total", "SLA alerts opened")
sla_resolved_total = Counter("tournament_hub_sla_resolved_total", "SLA alerts auto-resolved")
sla_last_scan = Gauge("tournament_hub_sla_last_scan_timestamp", "Last successful SLA scan")
slo_snapshots_total = Counter(
    "tournament_hub_slo_snapshots_total",
    "Tournament reliability snapshots captured",
)
slo_pruned_total = Counter(
    "tournament_hub_slo_snapshots_pruned_total",
    "Expired reliability snapshots removed",
)
slo_last_snapshot = Gauge(
    "tournament_hub_slo_last_snapshot_timestamp",
    "Last successful SLO snapshot cycle",
)


async def _due_envelope() -> DeliveryEnvelope | None:
    now = datetime.now(UTC)
    async with SessionFactory() as session:
        outbox = await session.scalar(
            select(NotificationOutbox)
            .where(
                NotificationOutbox.status.in_({DeliveryStatus.PENDING, DeliveryStatus.RETRY}),
                or_(
                    NotificationOutbox.next_attempt_at.is_(None),
                    NotificationOutbox.next_attempt_at <= now,
                ),
                NotificationOutbox.channel != NotificationChannel.NONE,
            )
            .order_by(NotificationOutbox.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if outbox is None:
            return None
        outbox.status = DeliveryStatus.PROCESSING
        await session.commit()
        return DeliveryEnvelope(
            outbox_id=outbox.id,
            event_type=outbox.event_type,
            channel=outbox.channel,
            user_id=outbox.user_id,
            payload=json.loads(outbox.payload),
        )


async def _process(envelope: DeliveryEnvelope) -> None:
    async with SessionFactory() as session:
        outbox = await session.get(NotificationOutbox, envelope.outbox_id)
        if outbox is None or outbox.status == DeliveryStatus.DELIVERED:
            return
        outbox.status = DeliveryStatus.PROCESSING
        outbox.attempts += 1
        await session.commit()
        try:
            await deliver(session, envelope)
        except Exception as exc:
            permanent = isinstance(exc, PermanentDeliveryError)
            decision = policy.decide(outbox.attempts, permanent=permanent)
            outbox.status = DeliveryStatus.RETRY if decision.retry else DeliveryStatus.DEAD
            outbox.next_attempt_at = decision.next_attempt_at
            outbox.last_error = str(exc)[:2000]
            failed_total.labels(outbox.channel.value).inc()
        else:
            outbox.status = DeliveryStatus.DELIVERED
            outbox.delivered_at = datetime.now(UTC)
            outbox.next_attempt_at = None
            outbox.last_error = None
            delivered_total.labels(outbox.channel.value).inc()
        await session.commit()


async def _run_sla_scheduler(redis: Redis) -> None:
    if not settings.sla_scheduler_enabled:
        return
    interval = max(5, settings.sla_scheduler_interval_seconds)
    lock_key = "tournament-hub:sla-scheduler:lock"
    acquired = await redis.set(
        lock_key,
        datetime.now(UTC).isoformat(),
        ex=interval,
        nx=True,
    )
    if not acquired:
        return
    async with SessionFactory() as session:
        result = await scan_sla_matches(session, policy=sla_policy)
        await session.commit()
    sla_scans_total.inc()
    sla_opened_total.inc(result.opened_alerts)
    sla_resolved_total.inc(result.resolved_alerts)
    sla_last_scan.set(datetime.now(UTC).timestamp())
    await redis.set(
        "tournament-hub:sla-scheduler:last-result",
        json.dumps(
            {
                "scanned_matches": result.scanned_matches,
                "opened_alerts": result.opened_alerts,
                "updated_alerts": result.updated_alerts,
                "resolved_alerts": result.resolved_alerts,
                "completed_at": datetime.now(UTC).isoformat(),
            }
        ),
        ex=max(interval * 4, 120),
    )


async def _run_slo_snapshot_scheduler(redis: Redis) -> None:
    if not settings.slo_snapshot_enabled:
        return
    interval = max(60, settings.slo_snapshot_interval_seconds)
    acquired = await redis.set(
        "tournament-hub:slo-snapshot:lock",
        datetime.now(UTC).isoformat(),
        ex=interval,
        nx=True,
    )
    if not acquired:
        return
    async with SessionFactory() as session:
        snapshots = await capture_active_tournament_snapshots(session)
        pruned = await prune_slo_snapshots(
            session,
            retention_days=settings.slo_snapshot_retention_days,
        )
        await session.commit()
    slo_snapshots_total.inc(len(snapshots))
    slo_pruned_total.inc(pruned)
    completed_at = datetime.now(UTC)
    slo_last_snapshot.set(completed_at.timestamp())
    await redis.set(
        "tournament-hub:slo-snapshot:last-result",
        json.dumps(
            {
                "captured_snapshots": len(snapshots),
                "pruned_snapshots": pruned,
                "completed_at": completed_at.isoformat(),
            }
        ),
        ex=max(interval * 4, 1200),
    )


async def run_worker() -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    queue = NotificationQueue(redis)
    try:
        while True:
            await redis.set(
                "tournament-hub:worker:last-heartbeat",
                datetime.now(UTC).isoformat(),
                ex=120,
            )
            await _run_sla_scheduler(redis)
            await _run_slo_snapshot_scheduler(redis)
            queue_depth.set(await redis.llen(settings.delivery_queue_name))
            envelope = await queue.pop(block_seconds=settings.delivery_poll_seconds)
            if envelope is None:
                envelope = await _due_envelope()
            if envelope is not None:
                await _process(envelope)
    finally:
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run_worker())
