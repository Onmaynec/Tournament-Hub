from __future__ import annotations

import json
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.delivery import (
    DeliveryEnvelope,
    build_idempotency_key,
    preference_allows,
)
from tournament_hub.domain.enums import (
    DeliveryStatus,
    NotificationChannel,
    NotificationEventType,
)
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.delivery import NotificationQueue
from tournament_hub.infrastructure.models import NotificationOutbox, NotificationPreference

settings = get_settings()


async def enqueue_notification(
    session: AsyncSession,
    *,
    user_id: UUID | None,
    channel: NotificationChannel,
    event_type: NotificationEventType,
    subject: str,
    payload: dict[str, object],
    version: str | int = 1,
    redis: Redis | None = None,
) -> NotificationOutbox:
    key = build_idempotency_key(event_type, subject, user_id, version)
    existing = await session.scalar(
        select(NotificationOutbox).where(NotificationOutbox.idempotency_key == key)
    )
    if existing is not None:
        return existing

    if user_id is not None and event_type != NotificationEventType.DISCORD_AUTOMATION:
        preference = await session.scalar(
            select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        )
        if not preference_allows(event_type, preference):
            channel = NotificationChannel.NONE
        elif preference is not None:
            channel = preference.channel

    outbox = NotificationOutbox(
        user_id=user_id,
        channel=channel,
        event_type=event_type,
        payload=json.dumps(payload, ensure_ascii=False, default=str),
        idempotency_key=key,
        status=DeliveryStatus.PENDING,
    )
    session.add(outbox)
    await session.flush()

    if redis is not None and channel != NotificationChannel.NONE:
        envelope = DeliveryEnvelope(
            outbox_id=outbox.id,
            event_type=event_type,
            channel=channel,
            user_id=user_id,
            payload=payload,
        )
        await NotificationQueue(redis).push(envelope)
    return outbox
