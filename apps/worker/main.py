from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

from prometheus_client import Counter, Gauge
from redis.asyncio import Redis
from sqlalchemy import or_, select

from tournament_hub.application.delivery import DeliveryEnvelope, RetryPolicy
from tournament_hub.domain.enums import DeliveryStatus, NotificationChannel
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import SessionFactory
from tournament_hub.infrastructure.delivery import (
    NotificationQueue,
    PermanentDeliveryError,
    deliver,
)
from tournament_hub.infrastructure.models import NotificationOutbox

settings = get_settings()
policy = RetryPolicy(max_attempts=settings.delivery_max_attempts)
delivered_total = Counter("tournament_hub_delivery_total", "Delivered notifications", ["channel"])
failed_total = Counter("tournament_hub_delivery_failures_total", "Delivery failures", ["channel"])
queue_depth = Gauge("tournament_hub_delivery_queue_depth", "Redis delivery queue depth")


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
