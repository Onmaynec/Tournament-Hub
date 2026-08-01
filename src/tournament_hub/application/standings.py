from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class StandingMatch:
    participant_a_id: UUID
    participant_b_id: UUID
    score_a: int
    score_b: int


@dataclass(slots=True)
class StandingRow:
    participant_id: UUID
    name: str
    played: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    score_for: int = 0
    score_against: int = 0
    points: int = 0

    @property
    def score_difference(self) -> int:
        return self.score_for - self.score_against


class StandingsService:
    """Calculate deterministic Round Robin standings with stable tie-breakers."""

    def calculate(
        self,
        participants: dict[UUID, str],
        matches: list[StandingMatch],
        *,
        win_points: int = 3,
        draw_points: int = 1,
    ) -> list[StandingRow]:
        rows = {
            participant_id: StandingRow(participant_id=participant_id, name=name)
            for participant_id, name in participants.items()
        }
        for match in matches:
            row_a = rows.get(match.participant_a_id)
            row_b = rows.get(match.participant_b_id)
            if row_a is None or row_b is None:
                continue
            row_a.played += 1
            row_b.played += 1
            row_a.score_for += match.score_a
            row_a.score_against += match.score_b
            row_b.score_for += match.score_b
            row_b.score_against += match.score_a
            if match.score_a > match.score_b:
                row_a.wins += 1
                row_b.losses += 1
                row_a.points += win_points
            elif match.score_b > match.score_a:
                row_b.wins += 1
                row_a.losses += 1
                row_b.points += win_points
            else:
                row_a.draws += 1
                row_b.draws += 1
                row_a.points += draw_points
                row_b.points += draw_points
        return sorted(
            rows.values(),
            key=lambda row: (
                -row.points,
                -row.wins,
                -row.score_difference,
                -row.score_for,
                row.name.casefold(),
            ),
        )
