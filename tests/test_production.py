from datetime import UTC, datetime, timedelta

import pytest

from tournament_hub.application.live_matches import LiveClock
from tournament_hub.application.production import (
    SlaPolicy,
    SlaSnapshot,
    current_marker_offset,
    evaluate_sla,
    validate_marker_offset,
)
from tournament_hub.domain.enums import BroadcastStatus, MatchLiveState, SlaAlertKind

BASE = datetime(2026, 8, 2, 12, 0, tzinfo=UTC)


def test_sla_is_clear_before_thresholds() -> None:
    violations = evaluate_sla(
        SlaSnapshot(
            now=BASE,
            scheduled_at=BASE - timedelta(minutes=5),
            check_in_deadline=BASE - timedelta(minutes=2),
        )
    )

    assert violations == []


def test_check_in_grace_violation() -> None:
    violations = evaluate_sla(
        SlaSnapshot(
            now=BASE,
            check_in_deadline=BASE - timedelta(minutes=6),
            participant_a_checked_in=True,
            participant_b_checked_in=False,
        )
    )

    assert len(violations) == 1
    assert violations[0].kind == SlaAlertKind.CHECK_IN
    assert violations[0].observed_seconds == 360
    assert violations[0].severity == 1


def test_start_delay_escalates_severity() -> None:
    violations = evaluate_sla(
        SlaSnapshot(
            now=BASE,
            scheduled_at=BASE - timedelta(minutes=25),
            live_state=MatchLiveState.NOT_STARTED,
        )
    )

    assert violations[0].kind == SlaAlertKind.START_DELAY
    assert violations[0].severity == 2


def test_long_pause_violation() -> None:
    violations = evaluate_sla(
        SlaSnapshot(
            now=BASE,
            live_state=MatchLiveState.PAUSED,
            paused_at=BASE - timedelta(minutes=7),
        )
    )

    assert violations[0].kind == SlaAlertKind.LONG_PAUSE
    assert violations[0].observed_seconds == 420


def test_live_without_broadcast_violation() -> None:
    violations = evaluate_sla(
        SlaSnapshot(
            now=BASE,
            live_state=MatchLiveState.LIVE,
            live_started_at=BASE - timedelta(minutes=3),
            broadcast_status=BroadcastStatus.SCHEDULED,
        )
    )

    assert violations[0].kind == SlaAlertKind.BROADCAST_OFFLINE
    assert violations[0].observed_seconds == 180


def test_live_broadcast_clears_broadcast_sla() -> None:
    violations = evaluate_sla(
        SlaSnapshot(
            now=BASE,
            live_state=MatchLiveState.LIVE,
            live_started_at=BASE - timedelta(minutes=10),
            broadcast_status=BroadcastStatus.LIVE,
        )
    )

    assert violations == []


def test_custom_sla_policy_is_applied() -> None:
    violations = evaluate_sla(
        SlaSnapshot(
            now=BASE,
            live_state=MatchLiveState.PAUSED,
            paused_at=BASE - timedelta(seconds=45),
        ),
        SlaPolicy(long_pause_seconds=30),
    )

    assert violations[0].threshold_seconds == 30


def test_marker_offset_uses_active_clock() -> None:
    clock = LiveClock(
        state=MatchLiveState.LIVE,
        started_at=BASE,
        total_pause_seconds=120,
    )

    assert current_marker_offset(clock, BASE + timedelta(minutes=10)) == 480


def test_negative_marker_offset_is_rejected() -> None:
    with pytest.raises(ValueError, match="negative"):
        validate_marker_offset(-1, 30)


def test_marker_beyond_live_clock_is_rejected() -> None:
    with pytest.raises(ValueError, match="beyond"):
        validate_marker_offset(40, 30)


def test_marker_future_allowance_is_supported() -> None:
    assert validate_marker_offset(35, 30) == 35
