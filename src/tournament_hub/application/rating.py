from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RatingChange:
    old_a: int
    new_a: int
    old_b: int
    new_b: int


class RatingService:
    def __init__(self, k_factor: int = 32) -> None:
        if k_factor <= 0:
            raise ValueError("k_factor must be positive")
        self.k_factor = k_factor

    def calculate(self, rating_a: int, rating_b: int, score_a: float) -> RatingChange:
        if score_a not in {0.0, 0.5, 1.0}:
            raise ValueError("score_a must be 0.0, 0.5 or 1.0")
        expected_a = 1 / (1 + 10 ** ((rating_b - rating_a) / 400))
        expected_b = 1 - expected_a
        score_b = 1 - score_a
        new_a = round(rating_a + self.k_factor * (score_a - expected_a))
        new_b = round(rating_b + self.k_factor * (score_b - expected_b))
        return RatingChange(rating_a, new_a, rating_b, new_b)
