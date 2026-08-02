from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from tournament_hub.application.live_matches import LiveClock, active_duration_seconds, as_utc
from tournament_hub.domain.enums import BroadcastStatus, MatchLiveState, SlaAlertKind


@dataclass(frozen=True, slots=True)
class SlaPolicy:
    check_in_grace_seconds: int = 300
    start_delay_seconds: int = 600
    long_pause_seconds: int = 300
    broadcast_offline_seconds: int = 120


@dataclass(frozen=True, slots=True)
class SlaSnapshot:
    now: datetime
    scheduled_at: datetime | None = None
    check_in_deadline: datetime | None = None
    participant_a_checked_in: bool = False
    participant_b_checked_in: bool = False
    live_state: MatchLiveState = MatchLiveState.NOT_STARTED
    live_started_at: datetime | None = None
    paused_at: datetime | None = None
    broadcast_status: BroadcastStatus | None = None


@dataclass(frozen=True, slots=True)
class SlaViolation:
    kind: SlaAlertKind
    threshold_seconds: int
    observed_seconds: int
    severity: int
    message: str


def _elapsed(now: datetime, since: datetime | None) -> int:
    if since is None:
        return 0
    return max(0, int((as_utc(now) - as_utc(since)).total_seconds()))


def _severity(observed_seconds: int, threshold_seconds: int) -> int:
    threshold = max(1, threshold_seconds)
    if observed_seconds >= threshold * 4:
        return 3
    if observed_seconds >= threshold * 2:
        return 2
    return 1


def evaluate_sla(snapshot: SlaSnapshot, policy: SlaPolicy | None = None) -> list[SlaViolation]:
    """Return current live-operation SLA violations without persistence side effects."""
    rules = policy or SlaPolicy()
    now = as_utc(snapshot.now)
    violations: list[SlaViolation] = []

    if snapshot.check_in_deadline is not None and not (
        snapshot.participant_a_checked_in and snapshot.participant_b_checked_in
    ):
        overdue = _elapsed(now, snapshot.check_in_deadline)
        if overdue >= rules.check_in_grace_seconds:
            violations.append(
                SlaViolation(
                    kind=SlaAlertKind.CHECK_IN,
                    threshold_seconds=rules.check_in_grace_seconds,
                    observed_seconds=overdue,
                    severity=_severity(overdue, rules.check_in_grace_seconds),
                    message="Participant check-in exceeded the grace period",
                )
            )

    if (
        snapshot.scheduled_at is not None
        and snapshot.live_state == MatchLiveState.NOT_STARTED
    ):
        delay = _elapsed(now, snapshot.scheduled_at)
        if delay >= rules.start_delay_seconds:
            violations.append(
                SlaViolation(
                    kind=SlaAlertKind.START_DELAY,
                    threshold_seconds=rules.start_delay_seconds,
                    observed_seconds=delay,
                    severity=_severity(delay, rules.start_delay_seconds),
                    message="Live match start is delayed",
                )
            )

    if snapshot.live_state == MatchLiveState.PAUSED and snapshot.paused_at is not None:
        pause = _elapsed(now, snapshot.paused_at)
        if pause >= rules.long_pause_seconds:
            violations.append(
                SlaViolation(
                    kind=SlaAlertKind.LONG_PAUSE,
                    threshold_seconds=rules.long_pause_seconds,
                    observed_seconds=pause,
                    severity=_severity(pause, rules.long_pause_seconds),
                    message="Live match pause exceeded the allowed duration",
                )
            )

    if (
        snapshot.live_state == MatchLiveState.LIVE
        and snapshot.broadcast_status != BroadcastStatus.LIVE
        and snapshot.live_started_at is not None
    ):
        offline = _elapsed(now, snapshot.live_started_at)
        if offline >= rules.broadcast_offline_seconds:
            violations.append(
                SlaViolation(
                    kind=SlaAlertKind.BROADCAST_OFFLINE,
                    threshold_seconds=rules.broadcast_offline_seconds,
                    observed_seconds=offline,
                    severity=_severity(offline, rules.broadcast_offline_seconds),
                    message="Live match has no active broadcast",
                )
            )

    return violations


def current_marker_offset(clock: LiveClock, at: datetime | None = None) -> int:
    moment = at or datetime.now(UTC)
    return active_duration_seconds(clock, moment)


def validate_marker_offset(
    offset_seconds: int,
    active_seconds: int,
    *,
    future_allowance_seconds: int = 5,
) -> int:
    if offset_seconds < 0:
        raise ValueError("Replay marker offset cannot be negative")
    if offset_seconds > active_seconds + future_allowance_seconds:
        raise ValueError("Replay marker offset is beyond the active live clock")
    return offset_seconds
