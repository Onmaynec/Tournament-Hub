from tournament_hub.application.rating import RatingService


def test_equal_ratings_winner_gains_sixteen() -> None:
    change = RatingService(k_factor=32).calculate(1000, 1000, 1.0)
    assert change.new_a == 1016
    assert change.new_b == 984


def test_draw_keeps_equal_ratings() -> None:
    change = RatingService().calculate(1000, 1000, 0.5)
    assert change.new_a == 1000
    assert change.new_b == 1000
