from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ReliabilitySnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tournament_id: UUID
    source: str
    operational_matches: int
    live_matches: int
    available_live_matches: int
    protected_matches: int
    failover_ready_matches: int
    enabled_destinations: int
    healthy_destinations: int
    degraded_destinations: int
    failed_destinations: int
    open_sla_alerts: int
    critical_sla_alerts: int
    availability_percent: float
    redundancy_coverage_percent: float
    failover_ready_percent: float
    health_score: float
    captured_at: datetime


class SloTargetsRead(BaseModel):
    availability_percent: float = Field(ge=0, le=100)
    redundancy_coverage_percent: float = Field(ge=0, le=100)
    failover_ready_percent: float = Field(ge=0, le=100)


class SloSummaryRead(BaseModel):
    sample_count: int
    availability_percent: float
    redundancy_coverage_percent: float
    failover_ready_percent: float
    health_score: float
    error_budget_remaining_percent: float
    burn_rate: float
    status: str
    trend: str
    open_sla_alerts: int
    critical_sla_alerts: int


class SloDashboardRead(BaseModel):
    tournament_id: UUID
    window_hours: int
    generated_at: datetime
    targets: SloTargetsRead
    summary: SloSummaryRead
    snapshots: list[ReliabilitySnapshotRead]
