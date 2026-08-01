import json
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.infrastructure.models import AuditLog


def add_audit_log(
    session: AsyncSession,
    *,
    action: str,
    actor_id: UUID | None,
    tournament_id: UUID | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            action=action,
            actor_id=actor_id,
            tournament_id=tournament_id,
            details=json.dumps(details or {}, ensure_ascii=False, default=str),
        )
    )
