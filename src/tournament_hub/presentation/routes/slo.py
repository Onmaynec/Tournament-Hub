from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.slo import ReliabilitySample, SloTargets, aggregate_slo
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import Tournament
from tournament_hub.infrastructure.slo import capture_tournament_snapshot
from tournament_hub.infrastructure.slo_models import TournamentReliabilitySnapshot
from tournament_hub.presentation.dependencies import (
    current_user_id,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.slo_schemas import (
    ReliabilitySnapshotRead,
    SloDashboardRead,
    SloSummaryRead,
    SloTargetsRead,
)

router = APIRouter(prefix="/api/v1")


def _require_tournament_access(
    tournament: Tournament,
    claims: dict[str, object],
    user_id: UUID,
) -> None:
    if claims.get("role") == "organizer" and tournament.organizer_id != user_id:
        raise HTTPException(403, "Tournament organizer access required")


def _sample(snapshot: TournamentReliabilitySnapshot) -> ReliabilitySample:
    return ReliabilitySample(
        captured_at=snapshot.captured_at,
        availability_percent=snapshot.availability_percent,
        redundancy_coverage_percent=snapshot.redundancy_coverage_percent,
        failover_ready_percent=snapshot.failover_ready_percent,
        health_score=snapshot.health_score,
        open_sla_alerts=snapshot.open_sla_alerts,
        critical_sla_alerts=snapshot.critical_sla_alerts,
    )


@router.post(
    "/tournaments/{tournament_id}/reliability-snapshots",
    response_model=ReliabilitySnapshotRead,
    status_code=201,
)
async def create_reliability_snapshot(
    tournament_id: UUID,
    claims: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> TournamentReliabilitySnapshot:
    tournament = await tournament_or_404(session, tournament_id)
    _require_tournament_access(tournament, claims, user_id)
    snapshot = await capture_tournament_snapshot(
        session,
        tournament_id,
        source="manual",
    )
    add_audit_log(
        session,
        action="tournament.reliability.snapshot",
        actor_id=user_id,
        tournament_id=tournament_id,
        details={"snapshot_id": snapshot.id, "source": "manual"},
    )
    await session.commit()
    await session.refresh(snapshot)
    return snapshot


@router.get(
    "/tournaments/{tournament_id}/slo-dashboard",
    response_model=SloDashboardRead,
)
async def slo_dashboard(
    tournament_id: UUID,
    window_hours: int = Query(default=24, ge=1, le=720),
    availability_target: float = Query(default=99.5, ge=90, le=100),
    redundancy_target: float = Query(default=90.0, ge=0, le=100),
    failover_target: float = Query(default=90.0, ge=0, le=100),
    limit: int = Query(default=500, ge=1, le=2000),
    claims: dict[str, object] = Depends(organizer_claims),
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> SloDashboardRead:
    tournament = await tournament_or_404(session, tournament_id)
    _require_tournament_access(tournament, claims, user_id)
    since = datetime.now(UTC) - timedelta(hours=window_hours)
    rows = list(
        await session.scalars(
            select(TournamentReliabilitySnapshot)
            .where(
                TournamentReliabilitySnapshot.tournament_id == tournament_id,
                TournamentReliabilitySnapshot.captured_at >= since,
            )
            .order_by(TournamentReliabilitySnapshot.captured_at.desc())
            .limit(limit)
        )
    )
    rows.reverse()
    targets = SloTargets(
        availability_percent=availability_target,
        redundancy_coverage_percent=redundancy_target,
        failover_ready_percent=failover_target,
    )
    summary = aggregate_slo([_sample(item) for item in rows], targets=targets)
    return SloDashboardRead(
        tournament_id=tournament_id,
        window_hours=window_hours,
        generated_at=datetime.now(UTC),
        targets=SloTargetsRead(
            availability_percent=targets.availability_percent,
            redundancy_coverage_percent=targets.redundancy_coverage_percent,
            failover_ready_percent=targets.failover_ready_percent,
        ),
        summary=SloSummaryRead(
            sample_count=summary.sample_count,
            availability_percent=summary.availability_percent,
            redundancy_coverage_percent=summary.redundancy_coverage_percent,
            failover_ready_percent=summary.failover_ready_percent,
            health_score=summary.health_score,
            error_budget_remaining_percent=summary.error_budget_remaining_percent,
            burn_rate=summary.burn_rate,
            status=summary.status,
            trend=summary.trend,
            open_sla_alerts=summary.open_sla_alerts,
            critical_sla_alerts=summary.critical_sla_alerts,
        ),
        snapshots=[ReliabilitySnapshotRead.model_validate(item) for item in rows],
    )
