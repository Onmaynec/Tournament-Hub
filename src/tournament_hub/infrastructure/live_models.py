from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from tournament_hub.domain.enums import (
    BroadcastPlatform,
    BroadcastStatus,
    MatchLiveState,
    MatchTimelineEventType,
)
from tournament_hub.infrastructure.database import Base
from tournament_hub.infrastructure.models import TimestampMixin, now_utc


class MatchRefereeAssignment(Base, TimestampMixin):
    __tablename__ = "match_referee_assignments"
    __table_args__ = (UniqueConstraint("match_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    referee_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    assigned_by_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    notes: Mapped[str] = mapped_column(Text, default="")


class MatchLiveSession(Base, TimestampMixin):
    __tablename__ = "match_live_sessions"
    __table_args__ = (UniqueConstraint("match_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    state: Mapped[MatchLiveState] = mapped_column(
        Enum(MatchLiveState), default=MatchLiveState.NOT_STARTED, index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_pause_seconds: Mapped[int] = mapped_column(Integer, default=0)
    updated_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class MatchBroadcast(Base, TimestampMixin):
    __tablename__ = "match_broadcasts"
    __table_args__ = (
        UniqueConstraint("match_id"),
        Index("ix_match_broadcasts_status_featured", "status", "is_featured"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[BroadcastPlatform] = mapped_column(
        Enum(BroadcastPlatform), default=BroadcastPlatform.CUSTOM
    )
    stream_url: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(180), default="")
    language: Mapped[str] = mapped_column(String(16), default="en")
    caster_names: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[BroadcastStatus] = mapped_column(
        Enum(BroadcastStatus), default=BroadcastStatus.DRAFT, index=True
    )
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MatchTimelineEvent(Base):
    __tablename__ = "match_timeline_events"
    __table_args__ = (
        UniqueConstraint("match_id", "sequence"),
        Index("ix_match_timeline_match_occurred", "match_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    sequence: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[MatchTimelineEventType] = mapped_column(
        Enum(MatchTimelineEventType), index=True
    )
    created_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    note: Mapped[str] = mapped_column(Text, default="")
    event_data: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )
