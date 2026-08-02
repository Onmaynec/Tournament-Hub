from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from tournament_hub.domain.enums import MatchStatus, SeriesFormat


TERMINAL_MATCH_STATUSES = {
    MatchStatus.COMPLETED,
    MatchStatus.TECHNICAL_WIN,
    MatchStatus.CANCELLED,
}


@dataclass(frozen=True, slots=True)
class OperationMatchState:
    status: MatchStatus
    series_format: SeriesFormat
    scheduled_at: datetime | None = None
    check_in_deadline: datetime | None = None
    participant_a_checked_in: bool = False
    participant_b_checked_in: bool = False
    pending_reschedule: bool = False
    veto_actions: int = 0
    map_count: int = 0


@dataclass(frozen=True, slots=True)
class OperationSummary:
    total_matches: int
    completed_matches: int
    scheduled_matches: int
    unscheduled_matches: int
    ready_matches: int
    needs_attention: int
    pending_reschedules: int


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def attention_reason(state: OperationMatchState, now: datetime | None = None) -> str:
    """Return the most important organizer action for a match."""
    current = _as_utc(now or datetime.now(UTC))
    if state.status == MatchStatus.DISPUTED:
        return "dispute"
    if state.pending_reschedule:
        return "reschedule"
    if state.status in TERMINAL_MATCH_STATUSES:
        return "completed"
    if state.scheduled_at is None:
        return "unscheduled"
    if (
        state.check_in_deadline is not None
        and current > _as_utc(state.check_in_deadline)
        and not (state.participant_a_checked_in and state.participant_b_checked_in)
    ):
        return "late_check_in"
    if state.series_format != SeriesFormat.BO1 and state.map_count == 0:
        return "veto_pending"
    if state.participant_a_checked_in and state.participant_b_checked_in:
        return "ready"
    return "scheduled"


def summarize_operations(
    states: list[OperationMatchState],
    now: datetime | None = None,
) -> OperationSummary:
    reasons = [attention_reason(state, now) for state in states]
    attention_reasons = {"dispute", "reschedule", "late_check_in", "unscheduled", "veto_pending"}
    return OperationSummary(
        total_matches=len(states),
        completed_matches=sum(reason == "completed" for reason in reasons),
        scheduled_matches=sum(state.scheduled_at is not None for state in states),
        unscheduled_matches=sum(reason == "unscheduled" for reason in reasons),
        ready_matches=sum(reason == "ready" for reason in reasons),
        needs_attention=sum(reason in attention_reasons for reason in reasons),
        pending_reschedules=sum(state.pending_reschedule for state in states),
    )
