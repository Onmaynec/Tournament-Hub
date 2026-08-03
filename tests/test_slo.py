from datetime import UTC, datetime, timedelta

from tournament_hub.application.slo import (
    ReliabilitySample,
    SloTargets,
    SnapshotInputs,
    aggregate_slo,
    calculate_snapshot_metrics,
)


def sample(
    minute: int,
    *,
    availability: float,
    redundancy: float = 100.0,
    failover: float = 100.0,
    health: float = 100.0,
    open_alerts: int = 0,
    critical_alerts: int = 0,
) -> ReliabilitySample:
    return ReliabilitySample(
        captured_at=datetime(2026, 8, 3, 10, 0, tzinfo=UTC) + timedelta(minutes=minute),
        availability_percent=availability,
        redundancy_coverage_percent=redundancy,
        failover_ready_percent=failover,
        health_score=health,
        open_sla_alerts=open_alerts,
        critical_sla_alerts=critical_alerts,
    )


def test_snapshot_metrics_reward_available_redundant_matches() -> None:
    metrics = calculate_snapshot_metrics(
        SnapshotInputs(
            operational_matches=4,
            live_matches=2,
            available_live_matches=2,
            protected_matches=4,
            failover_ready_matches=4,
            enabled_destinations=8,
            healthy_destinations=8,
            degraded_destinations=0,
            failed_destinations=0,
            open_sla_alerts=0,
            critical_sla_alerts=0,
        )
    )
    assert metrics.availability_percent == 100.0
    assert metrics.redundancy_coverage_percent == 100.0
    assert metrics.failover_ready_percent == 100.0
    assert metrics.health_score == 100.0


def test_snapshot_metrics_penalize_alerts_and_failed_destinations() -> None:
    metrics = calculate_snapshot_metrics(
        SnapshotInputs(
            operational_matches=4,
            live_matches=2,
            available_live_matches=1,
            protected_matches=2,
            failover_ready_matches=1,
            enabled_destinations=5,
            healthy_destinations=2,
            degraded_destinations=1,
            failed_destinations=2,
            open_sla_alerts=3,
            critical_sla_alerts=1,
        )
    )
    assert metrics.availability_percent == 50.0
    assert metrics.health_score < 50.0


def test_slo_summary_reports_healthy_window() -> None:
    summary = aggregate_slo(
        [
            sample(0, availability=100.0),
            sample(5, availability=99.8),
        ]
    )
    assert summary.status == "healthy"
    assert summary.error_budget_remaining_percent > 0
    assert summary.burn_rate == 0.0


def test_slo_summary_detects_budget_breach_and_degrading_trend() -> None:
    summary = aggregate_slo(
        [
            sample(0, availability=100.0, health=95.0),
            sample(
                5,
                availability=98.0,
                redundancy=70.0,
                failover=60.0,
                health=60.0,
                open_alerts=2,
                critical_alerts=1,
            ),
        ],
        targets=SloTargets(availability_percent=99.5),
    )
    assert summary.status == "breached"
    assert summary.burn_rate >= 1.0
    assert summary.error_budget_remaining_percent == 0.0
    assert summary.trend == "degrading"


def test_empty_slo_window_is_explicit() -> None:
    summary = aggregate_slo([])
    assert summary.status == "no_data"
    assert summary.sample_count == 0
