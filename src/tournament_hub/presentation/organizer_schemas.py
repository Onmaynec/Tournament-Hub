from uuid import UUID

from pydantic import BaseModel

from tournament_hub.presentation.schemas import MatchRead, RescheduleRead, TournamentRead


class ConsoleTeamRead(BaseModel):
    id: UUID
    name: str
    tag: str
    rating: int


class ConsoleMatchRead(MatchRead):
    participant_a_name: str | None
    participant_a_tag: str | None
    participant_b_name: str | None
    participant_b_tag: str | None
    veto_actions: int
    map_count: int
    completed_map_count: int
    attention: str
    pending_reschedule: RescheduleRead | None = None


class ConsoleSummaryRead(BaseModel):
    total_matches: int
    completed_matches: int
    scheduled_matches: int
    unscheduled_matches: int
    ready_matches: int
    needs_attention: int
    pending_reschedules: int


class TournamentOperationsRead(BaseModel):
    tournament: TournamentRead
    teams: list[ConsoleTeamRead]
    matches: list[ConsoleMatchRead]
    summary: ConsoleSummaryRead
