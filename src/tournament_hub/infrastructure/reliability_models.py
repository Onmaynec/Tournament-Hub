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
    BroadcastDestinationStatus,
    BroadcastPlatform,
    ClipExportStatus,
    VodProvider,
    VodSyncStatus,
)
from tournament_hub.infrastructure.database import Base
from tournament_hub.infrastructure.models import TimestampMixin, now_utc


class MatchBroadcastDestination(Base, TimestampMixin):
    __tablename__ = "match_broadcast_destinations"
    __table_args__ = (
        UniqueConstraint("match_id", "label"),
        Index("ix_destination_match_priority", "match_id", "priority"),
        Index("ix_destination_primary_status", "match_id", "is_primary", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[BroadcastPlatform] = mapped_column(Enum(BroadcastPlatform), index=True)
    label: Mapped[str] = mapped_column(String(96))
    stream_url: Mapped[str] = mapped_column(String(500))
    priority: Mapped[int] = mapped_column(Integer, default=100)
    status: Mapped[BroadcastDestinationStatus] = mapped_column(
        Enum(BroadcastDestinationStatus),
        default=BroadcastDestinationStatus.STANDBY,
        index=True,
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    health_score: Mapped[int] = mapped_column(Integer, default=100)
    last_health_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    destination_data: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    created_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class MatchVodAsset(Base, TimestampMixin):
    __tablename__ = "match_vod_assets"
    __table_args__ = (
        UniqueConstraint("match_id", "provider", "external_id"),
        Index("ix_vod_match_sync", "match_id", "sync_status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[VodProvider] = mapped_column(Enum(VodProvider), index=True)
    external_id: Mapped[str] = mapped_column(String(180))
    vod_url: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(240), default="")
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    sync_status: Mapped[VodSyncStatus] = mapped_column(
        Enum(VodSyncStatus), default=VodSyncStatus.PENDING, index=True
    )
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_error: Mapped[str] = mapped_column(Text, default="")
    provider_data: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    created_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class MatchClipExport(Base, TimestampMixin):
    __tablename__ = "match_clip_exports"
    __table_args__ = (
        Index("ix_clip_match_status", "match_id", "status"),
        Index("ix_clip_marker", "marker_id"),
        Index("ix_clip_status_due", "status", "next_attempt_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    marker_id: Mapped[UUID] = mapped_column(
        ForeignKey("match_replay_markers.id", ondelete="CASCADE"), index=True
    )
    vod_asset_id: Mapped[UUID] = mapped_column(
        ForeignKey("match_vod_assets.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ClipExportStatus] = mapped_column(
        Enum(ClipExportStatus), default=ClipExportStatus.QUEUED, index=True
    )
    start_seconds: Mapped[int] = mapped_column(Integer)
    end_seconds: Mapped[int] = mapped_column(Integer)
    clip_url: Mapped[str] = mapped_column(String(500), default="")
    provider_job_id: Mapped[str] = mapped_column(String(180), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    leased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_owner: Mapped[str] = mapped_column(String(96), default="")
    adapter_name: Mapped[str] = mapped_column(String(120), default="")
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requested_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TournamentOverlayTemplate(Base, TimestampMixin):
    __tablename__ = "tournament_overlay_templates"
    __table_args__ = (
        UniqueConstraint("tournament_id", "slug"),
        Index("ix_overlay_template_default", "tournament_id", "is_default"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(96))
    theme: Mapped[str] = mapped_column(String(24), default="dark")
    layout: Mapped[str] = mapped_column(String(24), default="scorebar")
    primary_color: Mapped[str] = mapped_column(String(16), default="#0f172a")
    accent_color: Mapped[str] = mapped_column(String(16), default="#22d3ee")
    text_color: Mapped[str] = mapped_column(String(16), default="#f8fafc")
    logo_url: Mapped[str] = mapped_column(String(500), default="")
    sponsor_text: Mapped[str] = mapped_column(String(180), default="")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class MatchOverlayBinding(Base, TimestampMixin):
    __tablename__ = "match_overlay_bindings"
    __table_args__ = (UniqueConstraint("match_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    template_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournament_overlay_templates.id", ondelete="CASCADE"), index=True
    )
    updated_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class MatchProductionReport(Base):
    __tablename__ = "match_production_reports"
    __table_args__ = (
        UniqueConstraint("match_id", "version"),
        Index("ix_production_report_match_generated", "match_id", "generated_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    grade: Mapped[str] = mapped_column(String(4))
    summary: Mapped[str] = mapped_column(Text)
    report_data: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    generated_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, index=True
    )
