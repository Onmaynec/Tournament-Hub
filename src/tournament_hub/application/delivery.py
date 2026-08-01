from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from tournament_hub.domain.enums import NotificationChannel, NotificationEventType


@dataclass(frozen=True, slots=True)
class DeliveryEnvelope:
    outbox_id: UUID
    event_type: NotificationEventType
    channel: NotificationChannel
    user_id: UUID | None
    payload: dict[str, Any]

    def dumps(self) -> str:
        return json.dumps(
            {
                "outbox_id": str(self.outbox_id),
                "event_type": self.event_type,
                "channel": self.channel,
                "user_id": str(self.user_id) if self.user_id else None,
                "payload": self.payload,
            },
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )

    @classmethod
    def loads(cls, raw: str) -> DeliveryEnvelope:
        data = json.loads(raw)
        return cls(
            outbox_id=UUID(data["outbox_id"]),
            event_type=NotificationEventType(data["event_type"]),
            channel=NotificationChannel(data["channel"]),
            user_id=UUID(data["user_id"]) if data.get("user_id") else None,
            payload=dict(data.get("payload") or {}),
        )


@dataclass(frozen=True, slots=True)
class RetryDecision:
    retry: bool
    next_attempt_at: datetime | None


class RetryPolicy:
    def __init__(self, *, max_attempts: int = 5, base_seconds: int = 15) -> None:
        self.max_attempts = max_attempts
        self.base_seconds = base_seconds

    def decide(self, attempts: int, *, permanent: bool = False) -> RetryDecision:
        if permanent or attempts >= self.max_attempts:
            return RetryDecision(retry=False, next_attempt_at=None)
        delay = self.base_seconds * (2 ** max(0, attempts - 1))
        return RetryDecision(
            retry=True,
            next_attempt_at=datetime.now(UTC) + timedelta(seconds=delay),
        )


def build_idempotency_key(
    event_type: NotificationEventType,
    subject: str,
    recipient: UUID | None,
    version: str | int = 1,
) -> str:
    raw = f"{event_type}:{subject}:{recipient or 'system'}:{version}"
    digest = hashlib.sha256(raw.encode()).hexdigest()[:24]
    return f"{event_type}:{digest}"


def preference_flag(event_type: NotificationEventType) -> str | None:
    return {
        NotificationEventType.TEAM_UPDATE: "team_updates",
        NotificationEventType.TOURNAMENT_UPDATE: "tournament_updates",
        NotificationEventType.MATCH_REMINDER: "match_reminders",
        NotificationEventType.DISPUTE_UPDATE: "dispute_updates",
    }.get(event_type)


def preference_allows(event_type: NotificationEventType, preference: object | None) -> bool:
    if event_type == NotificationEventType.DISCORD_AUTOMATION:
        return True
    if preference is None:
        return True
    flag = preference_flag(event_type)
    return bool(getattr(preference, flag, True)) if flag else True
