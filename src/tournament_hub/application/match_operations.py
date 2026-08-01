from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from tournament_hub.domain.enums import MapVetoAction, SeriesFormat

SERIES_MAPS: dict[SeriesFormat, int] = {
    SeriesFormat.BO1: 1,
    SeriesFormat.BO3: 3,
    SeriesFormat.BO5: 5,
}

MINIMUM_MAP_POOL: dict[SeriesFormat, int] = {
    SeriesFormat.BO1: 3,
    SeriesFormat.BO3: 5,
    SeriesFormat.BO5: 7,
}

SERIES_DURATION_MINUTES: dict[SeriesFormat, int] = {
    SeriesFormat.BO1: 60,
    SeriesFormat.BO3: 120,
    SeriesFormat.BO5: 180,
}


@dataclass(frozen=True, slots=True)
class VetoStep:
    action: MapVetoAction
    team_slot: str | None


@dataclass(frozen=True, slots=True)
class CalendarMatch:
    match_id: UUID
    number: int
    scheduled_at: datetime
    series_format: SeriesFormat
    participant_a: str
    participant_b: str
    public_url: str | None = None


def maps_in_series(series_format: SeriesFormat) -> int:
    return SERIES_MAPS[series_format]


def wins_required(series_format: SeriesFormat) -> int:
    return maps_in_series(series_format) // 2 + 1


def normalize_map_pool(map_names: list[str], series_format: SeriesFormat) -> list[str]:
    normalized = [" ".join(name.strip().split()) for name in map_names]
    if any(not name for name in normalized):
        raise ValueError("Map names cannot be empty")
    if any(len(name) > 80 for name in normalized):
        raise ValueError("Map names cannot exceed 80 characters")
    if len({name.casefold() for name in normalized}) != len(normalized):
        raise ValueError("Map pool contains duplicate names")
    minimum = MINIMUM_MAP_POOL[series_format]
    if len(normalized) < minimum:
        raise ValueError(f"{series_format.value.upper()} requires at least {minimum} maps")
    return normalized


def next_veto_step(
    series_format: SeriesFormat,
    actions: list[MapVetoAction],
    remaining_maps: int,
) -> VetoStep | None:
    selected = sum(action in {MapVetoAction.PICK, MapVetoAction.DECIDER} for action in actions)
    if selected >= maps_in_series(series_format):
        return None
    if remaining_maps <= 0:
        raise ValueError("Map pool is exhausted before veto is complete")
    if remaining_maps == 1:
        return VetoStep(MapVetoAction.DECIDER, None)

    picks_before_decider = maps_in_series(series_format) - 1
    pick_count = sum(action == MapVetoAction.PICK for action in actions)
    if pick_count < picks_before_decider:
        return VetoStep(MapVetoAction.PICK, "a" if pick_count % 2 == 0 else "b")

    ban_count = sum(action == MapVetoAction.BAN for action in actions)
    return VetoStep(MapVetoAction.BAN, "a" if ban_count % 2 == 0 else "b")


def series_score(
    participant_a_id: UUID,
    participant_b_id: UUID,
    map_winner_ids: list[UUID],
) -> tuple[int, int]:
    return (
        sum(winner_id == participant_a_id for winner_id in map_winner_ids),
        sum(winner_id == participant_b_id for winner_id in map_winner_ids),
    )


def series_winner(
    participant_a_id: UUID,
    participant_b_id: UUID,
    map_winner_ids: list[UUID],
    series_format: SeriesFormat,
) -> UUID | None:
    score_a, score_b = series_score(participant_a_id, participant_b_id, map_winner_ids)
    required = wins_required(series_format)
    if score_a >= required:
        return participant_a_id
    if score_b >= required:
        return participant_b_id
    return None


def check_in_window(
    now: datetime,
    opens_at: datetime | None,
    deadline: datetime | None,
) -> str:
    current = _as_utc(now)
    if opens_at is None or deadline is None:
        return "unscheduled"
    if current < _as_utc(opens_at):
        return "not_open"
    if current > _as_utc(deadline):
        return "closed"
    return "open"


def build_ics_calendar(tournament_name: str, matches: list[CalendarMatch]) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Tournament Hub//Match Operations//RU",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape_ics(tournament_name)}",
    ]
    generated_at = datetime.now(UTC)
    for match in sorted(matches, key=lambda item: (item.scheduled_at, item.number)):
        start = _as_utc(match.scheduled_at)
        end = start + timedelta(minutes=SERIES_DURATION_MINUTES[match.series_format])
        summary = f"Матч #{match.number}: {match.participant_a} — {match.participant_b}"
        description = f"{match.series_format.value.upper()} · Tournament Hub"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:match-{match.match_id}@tournament-hub",
                f"DTSTAMP:{_format_ics_datetime(generated_at)}",
                f"DTSTART:{_format_ics_datetime(start)}",
                f"DTEND:{_format_ics_datetime(end)}",
                f"SUMMARY:{_escape_ics(summary)}",
                f"DESCRIPTION:{_escape_ics(description)}",
            ]
        )
        if match.public_url:
            lines.append(f"URL:{_escape_ics(match.public_url)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_ics_line(line) for line in lines) + "\r\n"


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _format_ics_datetime(value: datetime) -> str:
    return _as_utc(value).strftime("%Y%m%dT%H%M%SZ")


def _escape_ics(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _fold_ics_line(value: str, limit: int = 73) -> str:
    if len(value) <= limit:
        return value
    chunks = [value[:limit]]
    remaining = value[limit:]
    while remaining:
        chunks.append(" " + remaining[: limit - 1])
        remaining = remaining[limit - 1 :]
    return "\r\n".join(chunks)
