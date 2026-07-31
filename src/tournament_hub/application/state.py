from tournament_hub.domain.enums import TournamentStatus
from tournament_hub.domain.exceptions import InvalidTournamentState


_ALLOWED: dict[TournamentStatus, set[TournamentStatus]] = {
    TournamentStatus.DRAFT: {TournamentStatus.REGISTRATION_OPEN, TournamentStatus.CANCELLED},
    TournamentStatus.REGISTRATION_OPEN: {
        TournamentStatus.REGISTRATION_CLOSED,
        TournamentStatus.CANCELLED,
    },
    TournamentStatus.REGISTRATION_CLOSED: {
        TournamentStatus.BRACKET_READY,
        TournamentStatus.CANCELLED,
    },
    TournamentStatus.BRACKET_READY: {TournamentStatus.ACTIVE, TournamentStatus.CANCELLED},
    TournamentStatus.ACTIVE: {TournamentStatus.COMPLETED, TournamentStatus.CANCELLED},
    TournamentStatus.COMPLETED: set(),
    TournamentStatus.CANCELLED: set(),
}


def ensure_transition(current: TournamentStatus, target: TournamentStatus) -> None:
    if target not in _ALLOWED[current]:
        raise InvalidTournamentState(f"Cannot transition from {current} to {target}")
