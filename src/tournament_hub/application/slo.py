from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import fmean


@dataclass(frozen=True, slots=True)
class SnapshotInputs:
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


@dataclass(frozen=True, slots=True)
class SnapshotMetrics:
    availability_percent: float
    redundancy_coverage_percent: float
    failover_ready_percent: float
    health_score: float


@dataclass(frozen=True, slots=True)
class ReliabilitySample:
    captured_at: datetime
    availability_percent: float
    redundancy_coverage_percent: float
    failover_ready_percent: float
    health_score: float
    open_sla_alerts: int
    critical_sla_alerts: int


@dataclass(frozen=True, slots=True)
class SloTargets:
    availability_percent: float = 99.5
    redundancy_coverage_percent: float = 90.0
    failover_ready_percent: float = 90.0


@dataclass(frozen=True, slots=True)
class SloSummary:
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


def _percentage(numerator: int, denominator: int, *, empty: float = 100.0) -> float:
    if denominator <= 0:
        return empty
    return round(max(0.0, min(100.0, numerator / denominator * 100.0)), 2)


def calculate_snapshot_metrics(values: SnapshotInputs) -> SnapshotMetrics:
    availability = _percentage(
        values.available_live_matches,
        values.live_matches,
        empty=100.0,
    )
    redundancy = _percentage(
        values.protected_matches,
        values.operational_matches,
        empty=100.0,
    )
    failover = _percentage(
        values.failover_ready_matches,
        values.operational_matches,
        empty=100.0,
    )
    alert_penalty = min(
        40.0,
        values.open_sla_alerts * 1.5
        + values.critical_sla_alerts * 6.0
        + values.failed_destinations * 2.0,
    )
    health = availability * 0.5 + redundancy * 0.25 + failover * 0.25 - alert_penalty
    return SnapshotMetrics(
        availability_percent=availability,
        redundancy_coverage_percent=redundancy,
        failover_ready_percent=failover,
        health_score=round(max(0.0, min(100.0, health)), 2),
    )


def aggregate_slo(
    samples: Sequence[ReliabilitySample],
    *,
    targets: SloTargets | None = None,
) -> SloSummary:
    selected_targets = targets or SloTargets()
    if not samples:
        return SloSummary(
            sample_count=0,
            availability_percent=100.0,
            redundancy_coverage_percent=100.0,
            failover_ready_percent=100.0,
            health_score=100.0,
            error_budget_remaining_percent=100.0,
            burn_rate=0.0,
            status="no_data",
            trend="stable",
            open_sla_alerts=0,
            critical_sla_alerts=0,
        )

    availability = round(fmean(item.availability_percent for item in samples), 2)
    redundancy = round(fmean(item.redundancy_coverage_percent for item in samples), 2)
    failover = round(fmean(item.failover_ready_percent for item in samples), 2)
    health = round(fmean(item.health_score for item in samples), 2)
    budget = max(0.01, 100.0 - selected_targets.availability_percent)
    burn_rate = round(
        max(0.0, selected_targets.availability_percent - availability) / budget,
        2,
    )
    remaining = round(max(0.0, 100.0 - burn_rate * 100.0), 2)
    latest = samples[-1]

    if latest.critical_sla_alerts > 0 or burn_rate >= 1.0:
        status = "breached"
    elif (
        availability < selected_targets.availability_percent
        or redundancy < selected_targets.redundancy_coverage_percent
        or failover < selected_targets.failover_ready_percent
        or burn_rate >= 0.5
    ):
        status = "at_risk"
    else:
        status = "healthy"

    delta = samples[-1].health_score - samples[0].health_score
    trend = "improving" if delta >= 2.0 else "degrading" if delta <= -2.0 else "stable"
    return SloSummary(
        sample_count=len(samples),
        availability_percent=availability,
        redundancy_coverage_percent=redundancy,
        failover_ready_percent=failover,
        health_score=health,
        error_budget_remaining_percent=remaining,
        burn_rate=burn_rate,
        status=status,
        trend=trend,
        open_sla_alerts=latest.open_sla_alerts,
        critical_sla_alerts=latest.critical_sla_alerts,
    )
