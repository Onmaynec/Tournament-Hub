import pytest

from tournament_hub.application.state import ensure_transition
from tournament_hub.domain.enums import TournamentStatus
from tournament_hub.domain.exceptions import InvalidTournamentState


def test_valid_transition() -> None:
    ensure_transition(TournamentStatus.DRAFT, TournamentStatus.REGISTRATION_OPEN)


def test_invalid_transition() -> None:
    with pytest.raises(InvalidTournamentState):
        ensure_transition(TournamentStatus.DRAFT, TournamentStatus.COMPLETED)
