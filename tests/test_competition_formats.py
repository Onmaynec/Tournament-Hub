from uuid import UUID, uuid4

from tournament_hub.application.brackets import BracketGenerator
from tournament_hub.application.standings import StandingMatch, StandingsService
from tournament_hub.domain.brackets import DoubleEliminationGenerator
from tournament_hub.domain.enums import BracketStage, TournamentFormat


def participants(count: int) -> list[tuple[UUID, str]]:
    return [(uuid4(), f"Team {index}") for index in range(1, count + 1)]


def test_double_elimination_four_teams_has_reset_final() -> None:
    generator = DoubleEliminationGenerator()
    nodes = generator.generate(generator.seed(participants(4), random_seed=7))

    assert len(nodes) == 7
    assert sum(node.bracket_stage == BracketStage.WINNERS for node in nodes) == 3
    assert sum(node.bracket_stage == BracketStage.LOSERS for node in nodes) == 2
    assert nodes[-2].bracket_stage == BracketStage.GRAND_FINAL
    assert nodes[-1].bracket_stage == BracketStage.RESET_FINAL
    assert nodes[-2].next_match_number == nodes[-1].number


def test_double_elimination_eight_teams_has_maximum_fifteen_matches() -> None:
    generator = DoubleEliminationGenerator()
    nodes = generator.generate(generator.seed(participants(8), random_seed=11))

    assert len(nodes) == 15
    winners_final = [
        node
        for node in nodes
        if node.bracket_stage == BracketStage.WINNERS and node.round_number == 3
    ][0]
    assert winners_final.next_slot == "a"
    assert winners_final.loser_next_slot == "b"


def test_byes_never_create_empty_first_round_match() -> None:
    generator = DoubleEliminationGenerator()
    nodes = generator.generate(generator.seed(participants(5), random_seed=19))
    first_round = [
        node
        for node in nodes
        if node.bracket_stage == BracketStage.WINNERS and node.round_number == 1
    ]

    assert len(first_round) == 4
    assert all(node.slot_a is not None or node.slot_b is not None for node in first_round)
    assert sum(node.is_bye for node in first_round) == 3


def test_round_robin_strategy_generates_every_pair_once() -> None:
    source = participants(5)
    facade = BracketGenerator()
    seeded = facade.seed(TournamentFormat.ROUND_ROBIN, source, random_seed=42)
    nodes = facade.generate(TournamentFormat.ROUND_ROBIN, seeded)

    actual_pairs = {
        frozenset((node.slot_a, node.slot_b))
        for node in nodes
        if node.slot_a is not None and node.slot_b is not None
    }
    assert len(actual_pairs) == 10
    assert len(nodes) == 15
    assert all(node.bracket_stage == BracketStage.ROUND_ROBIN for node in nodes)


def test_standings_use_points_then_score_difference() -> None:
    team_a, team_b, team_c = uuid4(), uuid4(), uuid4()
    rows = StandingsService().calculate(
        {team_a: "Alpha", team_b: "Bravo", team_c: "Charlie"},
        [
            StandingMatch(team_a, team_b, 2, 0),
            StandingMatch(team_b, team_c, 3, 1),
            StandingMatch(team_c, team_a, 1, 1),
        ],
    )

    assert [row.name for row in rows] == ["Alpha", "Bravo", "Charlie"]
    assert rows[0].points == 4
    assert rows[0].score_difference == 2
    assert rows[1].points == 3
