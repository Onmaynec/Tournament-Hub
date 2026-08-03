from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from tournament_hub.infrastructure.database import Base
from tournament_hub.infrastructure.models import now_utc


class TournamentReliabilitySnapshot(Base):
    __tablename__ = "tournament_reliability_snapshots"
    __table_args__ = (
        Index(
            "ix_reliability_snapshot_tournament_time",
            "tournament_id",
            "captured_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        index=True,
    )
    source: Mapped[str] = mapped_column(String(32), default="scheduler")
    operational_matches: Mapped[int] = mapped_column(Integer, default=0)
    live_matches: Mapped[int] = mapped_column(Integer, default=0)
    available_live_matches: Mapped[int] = mapped_column(Integer, default=0)
    protected_matches: Mapped[int] = mapped_column(Integer, default=0)
    failover_ready_matches: Mapped[int] = mapped_column(Integer, default=0)
    enabled_destinations: Mapped[int] = mapped_column(Integer, default=0)
    healthy_destinations: Mapped[int] = mapped_column(Integer, default=0)
    degraded_destinations: Mapped[int] = mapped_column(Integer, default=0)
    failed_destinations: Mapped[int] = mapped_column(Integer, default=0)
    open_sla_alerts: Mapped[int] = mapped_column(Integer, default=0)
    critical_sla_alerts: Mapped[int] = mapped_column(Integer, default=0)
    availability_percent: Mapped[float] = mapped_column(Float, default=100.0)
    redundancy_coverage_percent: Mapped[float] = mapped_column(Float, default=100.0)
    failover_ready_percent: Mapped[float] = mapped_column(Float, default=100.0)
    health_score: Mapped[float] = mapped_column(Float, default=100.0)
    snapshot_data: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_utc,
        index=True,
    )
