from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from tournament_hub.domain.enums import MatchLiveState


LIVE_ACTIONS = {"start", "pause", "resume", "end"}


@dataclass(frozen=True, slots=True)
class LiveClock:
    state: MatchLiveState = MatchLiveState.NOT_STARTED
    started_at: datetime | None = None
    paused_at: datetime | None = None
    ended_at: datetime | None = None
    total_pause_seconds: int = 0


@dataclass(frozen=True, slots=True)
class LiveAnalytics:
    sessions: int
    live_matches: int
    paused_matches: int
    ended_matches: int
    average_active_seconds: int
    total_pause_seconds: int


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def transition_live_clock(clock: LiveClock, action: str, at: datetime) -> LiveClock:
    """Apply one validated referee action to a live match clock."""
    moment = as_utc(at)
    if action not in LIVE_ACTIONS:
        raise ValueError("Unknown live action")

    if action == "start":
        if clock.state != MatchLiveState.NOT_STARTED:
            raise ValueError("Only a not-started match can be started")
        return LiveClock(state=MatchLiveState.LIVE, started_at=moment)

    if action == "pause":
        if clock.state != MatchLiveState.LIVE:
            raise ValueError("Only a live match can be paused")
        return LiveClock(
            state=MatchLiveState.PAUSED,
            started_at=clock.started_at,
            paused_at=moment,
            ended_at=clock.ended_at,
            total_pause_seconds=clock.total_pause_seconds,
        )

    if action == "resume":
        if clock.state != MatchLiveState.PAUSED or clock.paused_at is None:
            raise ValueError("Only a paused match can be resumed")
        pause_seconds = max(0, int((moment - as_utc(clock.paused_at)).total_seconds()))
        return LiveClock(
            state=MatchLiveState.LIVE,
            started_at=clock.started_at,
            paused_at=None,
            ended_at=clock.ended_at,
            total_pause_seconds=clock.total_pause_seconds + pause_seconds,
        )

    if clock.state not in {MatchLiveState.LIVE, MatchLiveState.PAUSED}:
        raise ValueError("Only a live or paused match can be ended")
    pause_seconds = clock.total_pause_seconds
    if clock.state == MatchLiveState.PAUSED and clock.paused_at is not None:
        pause_seconds += max(0, int((moment - as_utc(clock.paused_at)).total_seconds()))
    return LiveClock(
        state=MatchLiveState.ENDED,
        started_at=clock.started_at,
        paused_at=None,
        ended_at=moment,
        total_pause_seconds=pause_seconds,
    )


def active_duration_seconds(clock: LiveClock, now: datetime | None = None) -> int:
    if clock.started_at is None:
        return 0
    finish = clock.ended_at or now or datetime.now(UTC)
    elapsed = max(0, int((as_utc(finish) - as_utc(clock.started_at)).total_seconds()))
    current_pause = 0
    if clock.state == MatchLiveState.PAUSED and clock.paused_at is not None:
        current_pause = max(0, int((as_utc(finish) - as_utc(clock.paused_at)).total_seconds()))
    return max(0, elapsed - clock.total_pause_seconds - current_pause)


def summarize_live_sessions(
    clocks: list[LiveClock],
    now: datetime | None = None,
) -> LiveAnalytics:
    durations = [active_duration_seconds(clock, now) for clock in clocks if clock.started_at]
    return LiveAnalytics(
        sessions=len(clocks),
        live_matches=sum(clock.state == MatchLiveState.LIVE for clock in clocks),
        paused_matches=sum(clock.state == MatchLiveState.PAUSED for clock in clocks),
        ended_matches=sum(clock.state == MatchLiveState.ENDED for clock in clocks),
        average_active_seconds=(sum(durations) // len(durations) if durations else 0),
        total_pause_seconds=sum(clock.total_pause_seconds for clock in clocks),
    )
