from collections.abc import Iterable
from uuid import UUID

from tournament_hub.domain.brackets import (
    BracketMatch,
    DoubleEliminationGenerator,
    SeededParticipant,
    SingleEliminationGenerator,
    generate_round_robin,
)
from tournament_hub.domain.enums import TournamentFormat


class BracketGenerator:
    """Strategy facade for every supported tournament format."""

    def seed(
        self,
        tournament_format: TournamentFormat,
        participants: list[tuple[UUID, str]],
        *,
        random_seed: int | None,
    ) -> list[SeededParticipant]:
        generator = self._elimination_generator(tournament_format)
        if generator is not None:
            return generator.seed(participants, random_seed=random_seed)
        return SingleEliminationGenerator().seed(participants, random_seed=random_seed)

    def generate(
        self,
        tournament_format: TournamentFormat,
        participants: list[SeededParticipant],
    ) -> list[BracketMatch]:
        if tournament_format == TournamentFormat.SINGLE_ELIMINATION:
            return SingleEliminationGenerator().generate(participants)
        if tournament_format == TournamentFormat.DOUBLE_ELIMINATION:
            return DoubleEliminationGenerator().generate(participants)
        if tournament_format == TournamentFormat.ROUND_ROBIN:
            return generate_round_robin(participants)
        raise ValueError(f"Unsupported tournament format: {tournament_format}")

    @staticmethod
    def _elimination_generator(
        tournament_format: TournamentFormat,
    ) -> SingleEliminationGenerator | DoubleEliminationGenerator | None:
        if tournament_format == TournamentFormat.SINGLE_ELIMINATION:
            return SingleEliminationGenerator()
        if tournament_format == TournamentFormat.DOUBLE_ELIMINATION:
            return DoubleEliminationGenerator()
        return None


def participant_ids(nodes: Iterable[BracketMatch]) -> set[UUID]:
    result: set[UUID] = set()
    for node in nodes:
        if node.slot_a is not None:
            result.add(node.slot_a)
        if node.slot_b is not None:
            result.add(node.slot_b)
    return result
