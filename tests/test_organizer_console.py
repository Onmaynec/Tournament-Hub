from datetime import UTC, datetime, timedelta

from tournament_hub.application.organizer_console import (
    OperationMatchState,
    attention_reason,
    summarize_operations,
)
from tournament_hub.domain.enums import MatchStatus, SeriesFormat

NOW = datetime(2026, 8, 2, 10, 0, tzinfo=UTC)


def state(**changes: object) -> OperationMatchState:
    values: dict[str, object] = {
        "status": MatchStatus.READY,
        "series_format": SeriesFormat.BO1,
        "scheduled_at": NOW + timedelta(hours=2),
        "check_in_deadline": NOW + timedelta(hours=2, minutes=10),
    }
    values.update(changes)
    return OperationMatchState(**values)  # type: ignore[arg-type]


def test_dispute_has_highest_priority() -> None:
    item = state(status=MatchStatus.DISPUTED, pending_reschedule=True)
    assert attention_reason(item, NOW) == "dispute"


def test_pending_reschedule_is_highlighted() -> None:
    assert attention_reason(state(pending_reschedule=True), NOW) == "reschedule"


def test_unscheduled_match_requires_attention() -> None:
    assert attention_reason(state(scheduled_at=None, check_in_deadline=None), NOW) == "unscheduled"


def test_late_check_in_is_detected() -> None:
    item = state(
        check_in_deadline=NOW - timedelta(minutes=1),
        participant_a_checked_in=True,
        participant_b_checked_in=False,
    )
    assert attention_reason(item, NOW) == "late_check_in"


def test_bo3_without_maps_requires_veto() -> None:
    item = state(series_format=SeriesFormat.BO3, map_count=0)
    assert attention_reason(item, NOW) == "veto_pending"


def test_fully_checked_in_match_is_ready() -> None:
    item = state(participant_a_checked_in=True, participant_b_checked_in=True)
    assert attention_reason(item, NOW) == "ready"


def test_summary_counts_organizer_work() -> None:
    items = [
        state(status=MatchStatus.COMPLETED),
        state(scheduled_at=None, check_in_deadline=None),
        state(pending_reschedule=True),
        state(participant_a_checked_in=True, participant_b_checked_in=True),
    ]
    summary = summarize_operations(items, NOW)
    assert summary.total_matches == 4
    assert summary.completed_matches == 1
    assert summary.scheduled_matches == 3
    assert summary.unscheduled_matches == 1
    assert summary.ready_matches == 1
    assert summary.needs_attention == 2
    assert summary.pending_reschedules == 1
