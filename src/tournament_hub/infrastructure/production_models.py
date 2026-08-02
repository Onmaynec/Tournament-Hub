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
    CrewMemberStatus,
    MatchCrewRole,
    ReplayMarkerType,
    SlaAlertKind,
    SlaAlertStatus,
)
from tournament_hub.infrastructure.database import Base
from tournament_hub.infrastructure.models import TimestampMixin, now_utc


class MatchCrewMember(Base, TimestampMixin):
    __tablename__ = "match_crew_members"
    __table_args__ = (
        UniqueConstraint("match_id", "user_id"),
        Index("ix_match_crew_match_status", "match_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    role: Mapped[MatchCrewRole] = mapped_column(Enum(MatchCrewRole), index=True)
    status: Mapped[CrewMemberStatus] = mapped_column(
        Enum(CrewMemberStatus), default=CrewMemberStatus.ACTIVE, index=True
    )
    assigned_by_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str] = mapped_column(Text, default="")


class MatchCrewHandoff(Base):
    __tablename__ = "match_crew_handoffs"
    __table_args__ = (Index("ix_match_handoff_match_time", "match_id", "handed_off_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    from_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    to_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    created_by_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    note: Mapped[str] = mapped_column(Text, default="")
    handed_off_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )


class MatchReplayMarker(Base):
    __tablename__ = "match_replay_markers"
    __table_args__ = (
        Index("ix_replay_marker_match_offset", "match_id", "offset_seconds"),
        Index("ix_replay_marker_public", "match_id", "is_public"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    marker_type: Mapped[ReplayMarkerType] = mapped_column(
        Enum(ReplayMarkerType), index=True
    )
    label: Mapped[str] = mapped_column(String(180))
    offset_seconds: Mapped[int] = mapped_column(Integer)
    map_number: Mapped[int | None] = mapped_column(Integer)
    created_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    is_public: Mapped[bool] = mapped_column(Boolean, default=True)
    marker_data: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )


class MatchSlaAlert(Base):
    __tablename__ = "match_sla_alerts"
    __table_args__ = (
        Index("ix_sla_alert_match_status", "match_id", "status"),
        Index("ix_sla_alert_kind_opened", "kind", "opened_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[SlaAlertKind] = mapped_column(Enum(SlaAlertKind), index=True)
    status: Mapped[SlaAlertStatus] = mapped_column(
        Enum(SlaAlertStatus), default=SlaAlertStatus.OPEN, index=True
    )
    severity: Mapped[int] = mapped_column(Integer, default=1)
    threshold_seconds: Mapped[int] = mapped_column(Integer)
    observed_seconds: Mapped[int] = mapped_column(Integer)
    message: Mapped[str] = mapped_column(String(500))
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    resolution_note: Mapped[str] = mapped_column(Text, default="")


class MatchBroadcastOverlay(Base, TimestampMixin):
    __tablename__ = "match_broadcast_overlays"
    __table_args__ = (
        UniqueConstraint("match_id"),
        UniqueConstraint("slug"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    slug: Mapped[str] = mapped_column(String(96), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(180), default="")
    subtitle: Mapped[str] = mapped_column(String(180), default="")
    theme: Mapped[str] = mapped_column(String(24), default="transparent")
    show_score: Mapped[bool] = mapped_column(Boolean, default=True)
    show_timer: Mapped[bool] = mapped_column(Boolean, default=True)
    show_timeline: Mapped[bool] = mapped_column(Boolean, default=False)
    sponsor_text: Mapped[str] = mapped_column(String(180), default="")
    updated_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
