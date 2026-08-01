from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import NotificationPreference
from tournament_hub.presentation.dependencies import current_user_id
from tournament_hub.presentation.schemas import (
    NotificationPreferenceRead,
    NotificationPreferenceUpdate,
)

router = APIRouter(prefix="/api/v1")


async def _get_or_create(
    session: AsyncSession,
    user_id: UUID,
) -> NotificationPreference:
    preference = await session.scalar(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    )
    if preference is None:
        preference = NotificationPreference(user_id=user_id)
        session.add(preference)
        await session.flush()
    return preference


@router.get("/me/notification-preferences", response_model=NotificationPreferenceRead)
async def get_preferences(
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> NotificationPreference:
    preference = await _get_or_create(session, user_id)
    await session.commit()
    await session.refresh(preference)
    return preference


@router.patch("/me/notification-preferences", response_model=NotificationPreferenceRead)
async def update_preferences(
    payload: NotificationPreferenceUpdate,
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> NotificationPreference:
    preference = await _get_or_create(session, user_id)
    changes = payload.model_dump(exclude_none=True)
    for key, value in changes.items():
        setattr(preference, key, value)
    add_audit_log(
        session,
        action="notification_preferences.updated",
        actor_id=user_id,
        details=changes,
    )
    await session.commit()
    await session.refresh(preference)
    return preference
