from datetime import UTC, datetime, timedelta

import pytest

from tournament_hub.application.live_matches import (
    LiveClock,
    active_duration_seconds,
    summarize_live_sessions,
    transition_live_clock,
)
from tournament_hub.domain.enums import MatchLiveState


BASE = datetime(2026, 8, 2, 12, 0, tzinfo=UTC)


def test_live_match_full_lifecycle_tracks_pause_time() -> None:
    started = transition_live_clock(LiveClock(), "start", BASE)
    paused = transition_live_clock(started, "pause", BASE + timedelta(minutes=10))
    resumed = transition_live_clock(paused, "resume", BASE + timedelta(minutes=13))
    ended = transition_live_clock(resumed, "end", BASE + timedelta(minutes=30))

    assert ended.state == MatchLiveState.ENDED
    assert ended.total_pause_seconds == 180
    assert active_duration_seconds(ended) == 1620


def test_paused_match_can_be_ended_without_resume() -> None:
    started = transition_live_clock(LiveClock(), "start", BASE)
    paused = transition_live_clock(started, "pause", BASE + timedelta(minutes=5))
    ended = transition_live_clock(paused, "end", BASE + timedelta(minutes=7))

    assert ended.state == MatchLiveState.ENDED
    assert ended.total_pause_seconds == 120
    assert active_duration_seconds(ended) == 300


@pytest.mark.parametrize(
    ("clock", "action"),
    [
        (LiveClock(), "pause"),
        (LiveClock(), "resume"),
        (LiveClock(), "end"),
        (LiveClock(state=MatchLiveState.LIVE, started_at=BASE), "start"),
        (LiveClock(state=MatchLiveState.PAUSED, started_at=BASE), "resume"),
    ],
)
def test_invalid_live_transitions_are_rejected(clock: LiveClock, action: str) -> None:
    with pytest.raises(ValueError):
        transition_live_clock(clock, action, BASE + timedelta(minutes=1))


def test_unknown_live_action_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown"):
        transition_live_clock(LiveClock(), "restart", BASE)


def test_active_duration_excludes_current_pause() -> None:
    clock = LiveClock(
        state=MatchLiveState.PAUSED,
        started_at=BASE,
        paused_at=BASE + timedelta(minutes=8),
        total_pause_seconds=60,
    )

    assert active_duration_seconds(clock, BASE + timedelta(minutes=12)) == 420


def test_live_analytics_summarizes_states_and_durations() -> None:
    clocks = [
        LiveClock(state=MatchLiveState.LIVE, started_at=BASE),
        LiveClock(
            state=MatchLiveState.PAUSED,
            started_at=BASE,
            paused_at=BASE + timedelta(minutes=4),
            total_pause_seconds=30,
        ),
        LiveClock(
            state=MatchLiveState.ENDED,
            started_at=BASE,
            ended_at=BASE + timedelta(minutes=12),
            total_pause_seconds=120,
        ),
    ]

    result = summarize_live_sessions(clocks, BASE + timedelta(minutes=10))

    assert result.sessions == 3
    assert result.live_matches == 1
    assert result.paused_matches == 1
    assert result.ended_matches == 1
    assert result.total_pause_seconds == 150
    assert result.average_active_seconds == 470
