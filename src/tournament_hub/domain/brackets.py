from dataclasses import dataclass
from math import ceil, log2
from random import Random
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SeededParticipant:
    id: UUID
    seed: int
    display_name: str


@dataclass(frozen=True, slots=True)
class BracketMatch:
    number: int
    round_number: int
    slot_a: UUID | None
    slot_b: UUID | None
    next_match_number: int | None
    next_slot: str | None
    is_bye: bool = False


class SingleEliminationGenerator:
    """Generate deterministic single-elimination brackets with BYE support."""

    def seed(
        self,
        participants: list[tuple[UUID, str]],
        *,
        random_seed: int | None = None,
    ) -> list[SeededParticipant]:
        if len(participants) < 2:
            raise ValueError("At least two participants are required")
        ordered = participants.copy()
        if random_seed is not None:
            Random(random_seed).shuffle(ordered)
        return [
            SeededParticipant(pid, index + 1, name)
            for index, (pid, name) in enumerate(ordered)
        ]

    def generate(self, participants: list[SeededParticipant]) -> list[BracketMatch]:
        count = len(participants)
        if count < 2:
            raise ValueError("At least two participants are required")

        size = 2 ** ceil(log2(count))
        slots: list[UUID | None] = [item.id for item in participants] + [None] * (size - count)
        rounds = int(log2(size))
        matches: list[BracketMatch] = []
        round_offsets: list[int] = []
        offset = 1
        for round_number in range(1, rounds + 1):
            round_offsets.append(offset)
            offset += size // (2**round_number)

        for round_number in range(1, rounds + 1):
            match_count = size // (2**round_number)
            for index in range(match_count):
                number = round_offsets[round_number - 1] + index
                if round_number == 1:
                    slot_a = slots[index * 2]
                    slot_b = slots[index * 2 + 1]
                else:
                    slot_a = None
                    slot_b = None

                next_number = None
                next_slot = None
                if round_number < rounds:
                    next_number = round_offsets[round_number] + index // 2
                    next_slot = "a" if index % 2 == 0 else "b"

                matches.append(
                    BracketMatch(
                        number=number,
                        round_number=round_number,
                        slot_a=slot_a,
                        slot_b=slot_b,
                        next_match_number=next_number,
                        next_slot=next_slot,
                        is_bye=round_number == 1 and (slot_a is None or slot_b is None),
                    )
                )
        return matches


def round_robin_pairs(participant_ids: list[UUID]) -> list[list[tuple[UUID, UUID | None]]]:
    """Circle-method schedule. None represents a bye."""
    if len(participant_ids) < 2:
        raise ValueError("At least two participants are required")
    players: list[UUID | None] = participant_ids.copy()
    if len(players) % 2:
        players.append(None)
    rounds: list[list[tuple[UUID, UUID | None]]] = []
    for _ in range(len(players) - 1):
        pairs: list[tuple[UUID, UUID | None]] = []
        for index in range(len(players) // 2):
            left, right = players[index], players[-index - 1]
            if left is not None:
                pairs.append((left, right))
            elif right is not None:
                pairs.append((right, None))
        rounds.append(pairs)
        players = [players[0], players[-1], *players[1:-1]]
    return rounds
