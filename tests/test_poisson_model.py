"""Poisson model: exact cells, symmetric draws, named tails."""

import pytest

from seasonline.errors import RefusalError
from seasonline.poisson_model import match_probabilities, poisson_bp


def test_poisson_cells_exact() -> None:
    assert poisson_bp(1000, 0) == 3679
    assert poisson_bp(1000, 1) == 3679
    assert poisson_bp(1000, 2) == 1839
    assert poisson_bp(2000, 2) == 2707
    assert sum(poisson_bp(1500, goals) for goals in range(13)) >= 9990


def test_match_probabilities_symmetric() -> None:
    outcome = match_probabilities(1200, 1200)
    assert outcome["home_win_bp"] == outcome["away_win_bp"]
    total = (outcome["home_win_bp"] + outcome["draw_bp"]
             + outcome["away_win_bp"])
    assert 9900 <= total <= 10000
    assert outcome["over_25_bp"] + outcome["under_25_bp"] == 10000
    assert outcome["home_tail_bp"] <= 5


def test_match_probabilities_favourite_and_tail() -> None:
    outcome = match_probabilities(3000, 500, cap=4)
    assert outcome["home_win_bp"] > outcome["away_win_bp"] * 4
    assert outcome["home_tail_bp"] > 0
    assert outcome["both_score_bp"] > 0


@pytest.mark.parametrize("call,code", [
    (lambda: poisson_bp(0, 1), "poisson_expected_range"),
    (lambda: poisson_bp(7000, 1), "poisson_expected_range"),
    (lambda: poisson_bp(1000, -1), "poisson_goals"),
    (lambda: match_probabilities(1000, 1000, cap=0), "poisson_cap_range"),
    (lambda: match_probabilities(1000, 1000, cap=13), "poisson_cap_range"),
])
def test_poisson_refusals(call, code) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code


def test_most_likely_and_expected_points() -> None:
    from seasonline.poisson_model import (
        clean_sheet_bp,
        expected_points_bp,
        most_likely_scorelines,
    )

    top = most_likely_scorelines(1500, 1000, limit=3)
    assert (top[0].home_goals, top[0].away_goals) == (1, 0)
    assert top[0].probability_bp >= top[1].probability_bp >= top[2].probability_bp
    home_points, away_points = expected_points_bp(1500, 1000)
    assert home_points > away_points > 0
    assert home_points + away_points <= 3000
    assert clean_sheet_bp(1000) == 3679
    with pytest.raises(RefusalError):
        most_likely_scorelines(1000, 1000, limit=0)
