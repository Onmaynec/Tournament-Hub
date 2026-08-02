from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from tournament_hub.application.reliability import (
    DestinationCandidate,
    ProductionReportMetrics,
    choose_failover_destination,
    clip_window,
    production_health_grade,
    production_summary,
    scheduler_due,
)
from tournament_hub.domain.enums import BroadcastDestinationStatus


def candidate(
    number: int,
    *,
    priority: int,
    status: BroadcastDestinationStatus = BroadcastDestinationStatus.STANDBY,
    enabled: bool = True,
    health_score: int = 100,
) -> DestinationCandidate:
    return DestinationCandidate(
        id=UUID(int=number),
        priority=priority,
        status=status,
        enabled=enabled,
        health_score=health_score,
    )


def test_scheduler_is_due_without_previous_run() -> None:
    assert scheduler_due(None)


def test_scheduler_respects_interval() -> None:
    now = datetime(2026, 8, 2, 9, 0, tzinfo=UTC)
    assert not scheduler_due(now - timedelta(seconds=29), now, 30)
    assert scheduler_due(now - timedelta(seconds=30), now, 30)


def test_failover_uses_lowest_priority_healthy_standby() -> None:
    selected = choose_failover_destination(
        [candidate(1, priority=20), candidate(2, priority=10)]
    )
    assert selected is not None
    assert selected.id == UUID(int=2)


def test_failover_prefers_standby_over_degraded() -> None:
    selected = choose_failover_destination(
        [
            candidate(
                1,
                priority=1,
                status=BroadcastDestinationStatus.DEGRADED,
                health_score=90,
            ),
            candidate(2, priority=50),
        ]
    )
    assert selected is not None
    assert selected.id == UUID(int=2)


def test_failover_ignores_disabled_failed_and_zero_health() -> None:
    selected = choose_failover_destination(
        [
            candidate(1, priority=1, enabled=False),
            candidate(2, priority=2, status=BroadcastDestinationStatus.FAILED),
            candidate(3, priority=3, health_score=0),
            candidate(4, priority=4),
        ]
    )
    assert selected is not None
    assert selected.id == UUID(int=4)


def test_failover_can_exclude_current_destination() -> None:
    selected = choose_failover_destination(
        [candidate(1, priority=1), candidate(2, priority=2)],
        exclude_id=UUID(int=1),
    )
    assert selected is not None
    assert selected.id == UUID(int=2)


def test_failover_returns_none_without_candidate() -> None:
    assert choose_failover_destination([candidate(1, priority=1, enabled=False)]) is None


def test_clip_window_clamps_to_vod_boundaries() -> None:
    assert clip_window(5, 100, pre_roll_seconds=8, post_roll_seconds=12) == (0, 17)
    assert clip_window(95, 100, pre_roll_seconds=8, post_roll_seconds=12) == (87, 100)


def test_clip_window_rejects_invalid_offsets() -> None:
    with pytest.raises(ValueError, match="negative"):
        clip_window(-1, 100)
    with pytest.raises(ValueError, match="outside"):
        clip_window(101, 100)


def test_healthy_production_receives_a_grade() -> None:
    metrics = ProductionReportMetrics(
        active_seconds=3600,
        total_pause_seconds=20,
        incidents=0,
        sla_alerts=0,
        failed_destinations=0,
        ready_clips=2,
        failed_clips=0,
    )
    assert production_health_grade(metrics) == "A"
    assert "no material production issues" in production_summary(metrics)


def test_incidents_and_failures_reduce_grade() -> None:
    metrics = ProductionReportMetrics(
        active_seconds=3600,
        total_pause_seconds=1000,
        incidents=5,
        sla_alerts=5,
        failed_destinations=3,
        ready_clips=0,
        failed_clips=3,
    )
    assert production_health_grade(metrics) == "F"
    summary = production_summary(metrics)
    assert "broadcast destination failures" in summary
    assert "SLA alerts" in summary
