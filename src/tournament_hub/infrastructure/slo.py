from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.slo import SnapshotInputs, calculate_snapshot_metrics
from tournament_hub.domain.enums import (
    BroadcastDestinationStatus,
    MatchLiveState,
    MatchStatus,
    SlaAlertStatus,
    TournamentStatus,
)
from tournament_hub.infrastructure.live_models import MatchLiveSession
from tournament_hub.infrastructure.models import Match, Tournament
from tournament_hub.infrastructure.production_models import MatchSlaAlert
from tournament_hub.infrastructure.reliability_models import MatchBroadcastDestination
from tournament_hub.infrastructure.slo_models import TournamentReliabilitySnapshot

TERMINAL_MATCH_STATUSES = {
    MatchStatus.COMPLETED,
    MatchStatus.TECHNICAL_WIN,
    MatchStatus.CANCELLED,
}
OPEN_SLA_STATUSES = {SlaAlertStatus.OPEN, SlaAlertStatus.ACKNOWLEDGED}
LIVE_STATES = {MatchLiveState.LIVE, MatchLiveState.PAUSED}


def _healthy(destination: MatchBroadcastDestination) -> bool:
    return (
        destination.is_enabled
        and destination.status
        in {BroadcastDestinationStatus.LIVE, BroadcastDestinationStatus.STANDBY}
        and destination.health_score >= 70
    )


def _failed(destination: MatchBroadcastDestination) -> bool:
    return destination.status == BroadcastDestinationStatus.FAILED or destination.health_score <= 0


async def capture_tournament_snapshot(
    session: AsyncSession,
    tournament_id: UUID,
    *,
    source: str = "scheduler",
) -> TournamentReliabilitySnapshot:
    matches = list(
        await session.scalars(
            select(Match).where(
                Match.tournament_id == tournament_id,
                Match.status.not_in(TERMINAL_MATCH_STATUSES),
            )
        )
    )
    match_ids = [match.id for match in matches]
    destinations: list[MatchBroadcastDestination] = []
    live_sessions: list[MatchLiveSession] = []
    alerts: list[MatchSlaAlert] = []
    if match_ids:
        destinations = list(
            await session.scalars(
                select(MatchBroadcastDestination).where(
                    MatchBroadcastDestination.match_id.in_(match_ids),
                    MatchBroadcastDestination.is_enabled.is_(True),
                )
            )
        )
        live_sessions = list(
            await session.scalars(
                select(MatchLiveSession).where(
                    MatchLiveSession.match_id.in_(match_ids),
                    MatchLiveSession.state.in_(LIVE_STATES),
                )
            )
        )
        alerts = list(
            await session.scalars(
                select(MatchSlaAlert).where(
                    MatchSlaAlert.match_id.in_(match_ids),
                    MatchSlaAlert.status.in_(OPEN_SLA_STATUSES),
                )
            )
        )

    destinations_by_match: dict[UUID, list[MatchBroadcastDestination]] = defaultdict(list)
    for destination in destinations:
        destinations_by_match[destination.match_id].append(destination)

    live_match_ids = {item.match_id for item in live_sessions}
    available_live_matches = 0
    protected_matches = 0
    failover_ready_matches = 0
    for match in matches:
        configured = destinations_by_match[match.id]
        healthy = [item for item in configured if _healthy(item)]
        if match.id in live_match_ids and healthy:
            available_live_matches += 1
        if len(configured) >= 2:
            protected_matches += 1
        if len(healthy) >= 2:
            failover_ready_matches += 1

    healthy_destinations = sum(_healthy(item) for item in destinations)
    failed_destinations = sum(_failed(item) for item in destinations)
    degraded_destinations = sum(
        item.status == BroadcastDestinationStatus.DEGRADED
        or (0 < item.health_score < 70 and not _failed(item))
        for item in destinations
    )
    critical_alerts = sum(item.severity >= 3 for item in alerts)
    values = SnapshotInputs(
        operational_matches=len(matches),
        live_matches=len(live_match_ids),
        available_live_matches=available_live_matches,
        protected_matches=protected_matches,
        failover_ready_matches=failover_ready_matches,
        enabled_destinations=len(destinations),
        healthy_destinations=healthy_destinations,
        degraded_destinations=degraded_destinations,
        failed_destinations=failed_destinations,
        open_sla_alerts=len(alerts),
        critical_sla_alerts=critical_alerts,
    )
    metrics = calculate_snapshot_metrics(values)
    snapshot = TournamentReliabilitySnapshot(
        tournament_id=tournament_id,
        source=source[:32],
        operational_matches=values.operational_matches,
        live_matches=values.live_matches,
        available_live_matches=values.available_live_matches,
        protected_matches=values.protected_matches,
        failover_ready_matches=values.failover_ready_matches,
        enabled_destinations=values.enabled_destinations,
        healthy_destinations=values.healthy_destinations,
        degraded_destinations=values.degraded_destinations,
        failed_destinations=values.failed_destinations,
        open_sla_alerts=values.open_sla_alerts,
        critical_sla_alerts=values.critical_sla_alerts,
        availability_percent=metrics.availability_percent,
        redundancy_coverage_percent=metrics.redundancy_coverage_percent,
        failover_ready_percent=metrics.failover_ready_percent,
        health_score=metrics.health_score,
        snapshot_data={
            "live_match_ids": sorted(str(item) for item in live_match_ids),
            "critical_alert_kinds": sorted(
                {item.kind.value for item in alerts if item.severity >= 3}
            ),
        },
    )
    session.add(snapshot)
    await session.flush()
    return snapshot


async def capture_active_tournament_snapshots(
    session: AsyncSession,
) -> list[TournamentReliabilitySnapshot]:
    tournament_ids = list(
        await session.scalars(
            select(Tournament.id).where(Tournament.status == TournamentStatus.ACTIVE)
        )
    )
    return [
        await capture_tournament_snapshot(session, tournament_id)
        for tournament_id in tournament_ids
    ]


async def prune_slo_snapshots(
    session: AsyncSession,
    *,
    retention_days: int,
    now: datetime | None = None,
) -> int:
    cutoff = (now or datetime.now(UTC)) - timedelta(days=max(1, retention_days))
    result = await session.execute(
        delete(TournamentReliabilitySnapshot).where(
            TournamentReliabilitySnapshot.captured_at < cutoff
        )
    )
    return int(getattr(result, "rowcount", 0) or 0)
