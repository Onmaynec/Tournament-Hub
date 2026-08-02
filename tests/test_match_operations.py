from datetime import UTC, datetime
from uuid import uuid4

import pytest

from tournament_hub.application.match_operations import (
    CalendarMatch,
    build_ics_calendar,
    check_in_window,
    maps_in_series,
    next_veto_step,
    normalize_map_pool,
    series_score,
    series_winner,
    wins_required,
)
from tournament_hub.domain.enums import MapVetoAction, SeriesFormat


def test_series_lengths_and_required_wins() -> None:
    assert maps_in_series(SeriesFormat.BO1) == 1
    assert maps_in_series(SeriesFormat.BO3) == 3
    assert maps_in_series(SeriesFormat.BO5) == 5
    assert wins_required(SeriesFormat.BO1) == 1
    assert wins_required(SeriesFormat.BO3) == 2
    assert wins_required(SeriesFormat.BO5) == 3


def test_map_pool_is_normalized_and_validated() -> None:
    assert normalize_map_pool(
        ["  Dust   II ", "Mirage", "Ancient", "Nuke", "Inferno"],
        SeriesFormat.BO3,
    ) == ["Dust II", "Mirage", "Ancient", "Nuke", "Inferno"]
    with pytest.raises(ValueError, match="duplicate"):
        normalize_map_pool(["Mirage", "mirage", "Nuke"], SeriesFormat.BO1)
    with pytest.raises(ValueError, match="at least 7"):
        normalize_map_pool(["A", "B", "C", "D", "E"], SeriesFormat.BO5)


def test_veto_sequence_for_bo3() -> None:
    assert next_veto_step(SeriesFormat.BO3, [], 7).action == MapVetoAction.PICK
    first = next_veto_step(SeriesFormat.BO3, [], 7)
    second = next_veto_step(SeriesFormat.BO3, [MapVetoAction.PICK], 6)
    ban = next_veto_step(
        SeriesFormat.BO3,
        [MapVetoAction.PICK, MapVetoAction.PICK],
        5,
    )
    decider = next_veto_step(
        SeriesFormat.BO3,
        [
            MapVetoAction.PICK,
            MapVetoAction.PICK,
            MapVetoAction.BAN,
            MapVetoAction.BAN,
            MapVetoAction.BAN,
            MapVetoAction.BAN,
        ],
        1,
    )
    assert first is not None and first.team_slot == "a"
    assert second is not None and second.team_slot == "b"
    assert ban is not None and ban.action == MapVetoAction.BAN and ban.team_slot == "a"
    assert decider is not None and decider.action == MapVetoAction.DECIDER
    assert decider.team_slot is None


def test_series_score_and_winner() -> None:
    team_a = uuid4()
    team_b = uuid4()
    winners = [team_a, team_b, team_a]
    assert series_score(team_a, team_b, winners) == (2, 1)
    assert series_winner(team_a, team_b, winners, SeriesFormat.BO3) == team_a
    assert series_winner(team_a, team_b, [team_a], SeriesFormat.BO3) is None


def test_check_in_window_states() -> None:
    now = datetime(2026, 8, 1, 12, 0, tzinfo=UTC)
    assert check_in_window(now, None, None) == "unscheduled"
    assert (
        check_in_window(
            now,
            datetime(2026, 8, 1, 12, 5, tzinfo=UTC),
            datetime(2026, 8, 1, 12, 30, tzinfo=UTC),
        )
        == "not_open"
    )
    assert (
        check_in_window(
            now,
            datetime(2026, 8, 1, 11, 30, tzinfo=UTC),
            datetime(2026, 8, 1, 12, 30, tzinfo=UTC),
        )
        == "open"
    )


def test_ics_calendar_contains_utc_match_event() -> None:
    match_id = uuid4()
    calendar = build_ics_calendar(
        "Summer Cup, Finals",
        [
            CalendarMatch(
                match_id=match_id,
                number=7,
                scheduled_at=datetime(2026, 8, 2, 15, 30, tzinfo=UTC),
                series_format=SeriesFormat.BO3,
                participant_a="NOVA",
                participant_b="Orbit",
                public_url="https://example.test/tournaments/summer-cup",
            )
        ],
    )
    assert "BEGIN:VCALENDAR" in calendar
    assert f"UID:match-{match_id}@tournament-hub" in calendar
    assert "DTSTART:20260802T153000Z" in calendar
    assert "DTEND:20260802T173000Z" in calendar
    assert "Summer Cup\\, Finals" in calendar
    assert calendar.endswith("END:VCALENDAR\r\n")
