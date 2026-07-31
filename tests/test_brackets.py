from uuid import uuid4

from tournament_hub.domain.brackets import SingleEliminationGenerator, round_robin_pairs


def participants(count: int):
    return [(uuid4(), f"Team {index}") for index in range(count)]


def test_single_elimination_four_teams() -> None:
    generator = SingleEliminationGenerator()
    seeded = generator.seed(participants(4), random_seed=42)
    matches = generator.generate(seeded)
    assert len(matches) == 3
    assert [match.round_number for match in matches] == [1, 1, 2]
    assert matches[-1].next_match_number is None


def test_single_elimination_three_teams_has_bye() -> None:
    generator = SingleEliminationGenerator()
    seeded = generator.seed(participants(3), random_seed=42)
    matches = generator.generate(seeded)
    assert len(matches) == 3
    assert sum(match.is_bye for match in matches) == 1


def test_seed_is_reproducible() -> None:
    source = participants(8)
    generator = SingleEliminationGenerator()
    first = generator.seed(source, random_seed=2026)
    second = generator.seed(source, random_seed=2026)
    assert [item.id for item in first] == [item.id for item in second]


def test_round_robin_has_expected_rounds() -> None:
    rounds = round_robin_pairs([uuid4() for _ in range(4)])
    assert len(rounds) == 3
    assert all(len(round_pairs) == 2 for round_pairs in rounds)
