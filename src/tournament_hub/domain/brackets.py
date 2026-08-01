from dataclasses import dataclass
from math import ceil, log2
from random import Random
from uuid import UUID

from tournament_hub.domain.enums import BracketStage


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
    loser_next_match_number: int | None = None
    loser_next_slot: str | None = None
    bracket_stage: BracketStage = BracketStage.WINNERS
    is_bye: bool = False


class SeedingService:
    """Create deterministic participant seeds for every tournament format."""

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


class SingleEliminationGenerator:
    """Generate deterministic single-elimination brackets with BYE support."""

    def seed(
        self,
        participants: list[tuple[UUID, str]],
        *,
        random_seed: int | None = None,
    ) -> list[SeededParticipant]:
        return SeedingService().seed(participants, random_seed=random_seed)

    def generate(self, participants: list[SeededParticipant]) -> list[BracketMatch]:
        count = len(participants)
        if count < 2:
            raise ValueError("At least two participants are required")

        size = 2 ** ceil(log2(count))
        slots = _first_round_slots(participants, size)
        rounds = int(log2(size))
        matches: list[BracketMatch] = []
        round_offsets = _round_offsets(size)

        for round_number in range(1, rounds + 1):
            match_count = size // (2**round_number)
            for index in range(match_count):
                number = round_offsets[round_number - 1] + index
                slot_a = slots[index * 2] if round_number == 1 else None
                slot_b = slots[index * 2 + 1] if round_number == 1 else None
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
                        bracket_stage=BracketStage.WINNERS,
                        is_bye=round_number == 1 and (slot_a is None or slot_b is None),
                    )
                )
        return matches


class DoubleEliminationGenerator:
    """Generate winners, losers and reset-final nodes for a double-elimination bracket.

    The lower bracket follows the common two-round-per-stage layout. A reset final is
    generated in a pending state and is activated only when the lower-bracket champion
    wins the first grand final.
    """

    def seed(
        self,
        participants: list[tuple[UUID, str]],
        *,
        random_seed: int | None = None,
    ) -> list[SeededParticipant]:
        return SeedingService().seed(participants, random_seed=random_seed)

    def generate(self, participants: list[SeededParticipant]) -> list[BracketMatch]:
        count = len(participants)
        if count < 2:
            raise ValueError("At least two participants are required")

        size = 2 ** ceil(log2(count))
        rounds = int(log2(size))
        slots = _first_round_slots(participants, size)
        winners_offsets = _round_offsets(size)
        winners_count = size - 1

        losers_round_count = max(0, 2 * (rounds - 1))
        losers_offsets: list[int] = []
        next_number = winners_count + 1
        for lower_round in range(1, losers_round_count + 1):
            losers_offsets.append(next_number)
            next_number += size // (2 ** (ceil(lower_round / 2) + 1))

        grand_final_number = next_number
        reset_final_number = grand_final_number + 1
        matches: list[BracketMatch] = []

        for round_number in range(1, rounds + 1):
            match_count = size // (2**round_number)
            for index in range(match_count):
                number = winners_offsets[round_number - 1] + index
                slot_a = slots[index * 2] if round_number == 1 else None
                slot_b = slots[index * 2 + 1] if round_number == 1 else None

                if round_number < rounds:
                    winner_target = winners_offsets[round_number] + index // 2
                    winner_slot = "a" if index % 2 == 0 else "b"
                else:
                    winner_target = grand_final_number
                    winner_slot = "a"

                if rounds == 1:
                    loser_target = grand_final_number
                    loser_slot = "b"
                elif round_number == 1:
                    loser_target = losers_offsets[0] + index // 2
                    loser_slot = "a" if index % 2 == 0 else "b"
                else:
                    lower_round = 2 * round_number - 2
                    loser_target = losers_offsets[lower_round - 1] + index
                    loser_slot = "b"

                matches.append(
                    BracketMatch(
                        number=number,
                        round_number=round_number,
                        slot_a=slot_a,
                        slot_b=slot_b,
                        next_match_number=winner_target,
                        next_slot=winner_slot,
                        loser_next_match_number=loser_target,
                        loser_next_slot=loser_slot,
                        bracket_stage=BracketStage.WINNERS,
                        is_bye=round_number == 1 and (slot_a is None or slot_b is None),
                    )
                )

        for lower_round in range(1, losers_round_count + 1):
            match_count = size // (2 ** (ceil(lower_round / 2) + 1))
            for index in range(match_count):
                number = losers_offsets[lower_round - 1] + index
                if lower_round < losers_round_count:
                    if lower_round % 2:
                        winner_target = losers_offsets[lower_round] + index
                        winner_slot = "a"
                    else:
                        winner_target = losers_offsets[lower_round] + index // 2
                        winner_slot = "a" if index % 2 == 0 else "b"
                else:
                    winner_target = grand_final_number
                    winner_slot = "b"

                matches.append(
                    BracketMatch(
                        number=number,
                        round_number=lower_round,
                        slot_a=None,
                        slot_b=None,
                        next_match_number=winner_target,
                        next_slot=winner_slot,
                        bracket_stage=BracketStage.LOSERS,
                    )
                )

        matches.extend(
            [
                BracketMatch(
                    number=grand_final_number,
                    round_number=1,
                    slot_a=None,
                    slot_b=None,
                    next_match_number=reset_final_number,
                    next_slot=None,
                    bracket_stage=BracketStage.GRAND_FINAL,
                ),
                BracketMatch(
                    number=reset_final_number,
                    round_number=2,
                    slot_a=None,
                    slot_b=None,
                    next_match_number=None,
                    next_slot=None,
                    bracket_stage=BracketStage.RESET_FINAL,
                ),
            ]
        )
        return matches


def round_robin_pairs(participant_ids: list[UUID]) -> list[list[tuple[UUID, UUID | None]]]:
    """Create a circle-method schedule. ``None`` represents a bye."""
    if len(participant_ids) < 2:
        raise ValueError("At least two participants are required")
    players: list[UUID | None] = []
    players.extend(participant_ids)
    if len(players) % 2:
        players.append(None)
    rounds: list[list[tuple[UUID, UUID | None]]] = []
    for round_index in range(len(players) - 1):
        pairs: list[tuple[UUID, UUID | None]] = []
        for index in range(len(players) // 2):
            left, right = players[index], players[-index - 1]
            if round_index % 2 and index == 0:
                left, right = right, left
            if left is not None:
                pairs.append((left, right))
            elif right is not None:
                pairs.append((right, None))
        rounds.append(pairs)
        players = [players[0], players[-1], *players[1:-1]]
    return rounds


def generate_round_robin(participants: list[SeededParticipant]) -> list[BracketMatch]:
    rounds = round_robin_pairs([participant.id for participant in participants])
    matches: list[BracketMatch] = []
    number = 1
    for round_number, pairs in enumerate(rounds, start=1):
        for participant_a, participant_b in pairs:
            matches.append(
                BracketMatch(
                    number=number,
                    round_number=round_number,
                    slot_a=participant_a,
                    slot_b=participant_b,
                    next_match_number=None,
                    next_slot=None,
                    bracket_stage=BracketStage.ROUND_ROBIN,
                    is_bye=participant_b is None,
                )
            )
            number += 1
    return matches


def _round_offsets(size: int) -> list[int]:
    rounds = int(log2(size))
    offsets: list[int] = []
    offset = 1
    for round_number in range(1, rounds + 1):
        offsets.append(offset)
        offset += size // (2**round_number)
    return offsets


def _first_round_slots(
    participants: list[SeededParticipant], size: int
) -> list[UUID | None]:
    """Distribute BYEs so a first-round match never contains two empty slots."""
    ids = [participant.id for participant in participants]
    bye_count = size - len(ids)
    slots: list[UUID | None] = []
    cursor = 0
    for match_index in range(size // 2):
        slots.append(ids[cursor])
        cursor += 1
        if match_index < bye_count:
            slots.append(None)
        else:
            slots.append(ids[cursor])
            cursor += 1
    return slots
