from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.delivery import DeliveryEnvelope
from tournament_hub.application.notifications import enqueue_notification
from tournament_hub.domain.enums import (
    DeliveryStatus,
    NotificationChannel,
    NotificationEventType,
)
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.delivery import NotificationQueue
from tournament_hub.infrastructure.models import NotificationOutbox
from tournament_hub.presentation.dependencies import organizer_claims
from tournament_hub.presentation.schemas import DeliveryEventCreate, DeliveryEventRead

router = APIRouter(prefix="/api/v1")
settings = get_settings()


@router.post("/notifications/events", response_model=DeliveryEventRead, status_code=201)
async def create_delivery_event(
    payload: DeliveryEventCreate,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> NotificationOutbox:
    try:
        event_type = NotificationEventType(payload.event_type)
    except ValueError as exc:
        raise HTTPException(422, "Unknown notification event type") from exc
    outbox = await enqueue_notification(
        session,
        user_id=payload.user_id,
        channel=payload.channel,
        event_type=event_type,
        subject=payload.subject,
        payload=payload.payload,
        version=payload.version,
    )
    await session.commit()
    await session.refresh(outbox)
    if outbox.channel != NotificationChannel.NONE:
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            await NotificationQueue(redis).push(
                DeliveryEnvelope(
                    outbox_id=outbox.id,
                    event_type=outbox.event_type,
                    channel=outbox.channel,
                    user_id=outbox.user_id,
                    payload=json.loads(outbox.payload),
                )
            )
        except Exception:
            pass
        finally:
            await redis.aclose()
    return outbox


@router.get("/notifications/outbox", response_model=list[DeliveryEventRead])
async def list_outbox(
    status: DeliveryStatus | None = None,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> list[NotificationOutbox]:
    query = select(NotificationOutbox).order_by(NotificationOutbox.created_at.desc()).limit(200)
    if status is not None:
        query = query.where(NotificationOutbox.status == status)
    return list(await session.scalars(query))


@router.post("/notifications/outbox/{outbox_id}/retry", response_model=DeliveryEventRead)
async def retry_outbox(
    outbox_id: UUID,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> NotificationOutbox:
    outbox = await session.get(NotificationOutbox, outbox_id)
    if outbox is None:
        raise HTTPException(404, "Outbox event not found")
    if outbox.status == DeliveryStatus.DELIVERED:
        raise HTTPException(409, "Delivered event cannot be retried")
    outbox.status = DeliveryStatus.PENDING
    outbox.next_attempt_at = datetime.now(UTC)
    outbox.last_error = None
    await session.commit()
    await session.refresh(outbox)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await NotificationQueue(redis).push(
            DeliveryEnvelope(
                outbox_id=outbox.id,
                event_type=outbox.event_type,
                channel=outbox.channel,
                user_id=outbox.user_id,
                payload=json.loads(outbox.payload),
            )
        )
    except Exception:
        pass
    finally:
        await redis.aclose()
    return outbox
