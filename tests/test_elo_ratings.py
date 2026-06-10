"""Elo seeding and expectation: exact basis-point values."""

import pytest

from seasonline.elo_ratings import BASE_RATING, EloConfig, expected_bp, seed_table
from seasonline.errors import RefusalError


def test_seed_defaults_and_ranking() -> None:
    table = seed_table((3, 1, 2), ((2, 1_700_000), (1, 1_400_000)))
    assert table.rating_of(3) == BASE_RATING
    assert table.played_of(2) == 0
    assert table.ranked() == ((2, 1_700_000), (3, 1_500_000), (1, 1_400_000))


@pytest.mark.parametrize("team_ids,ratings,code", [
    ((), (), "elo_no_teams"),
    ((1, 1), (), "elo_duplicate_team"),
    ((1,), ((2, 1_500_000),), "elo_unknown_team"),
    ((0,), (), "elo_team_id"),
    ((1,), ((1, 700_000),), "elo_rating_range"),
    ((1,), ((1, 2_700_000),), "elo_rating_range"),
])
def test_seed_refusals(team_ids, ratings, code) -> None:
    with pytest.raises(RefusalError) as caught:
        seed_table(team_ids, ratings)
    assert caught.value.code == code


def test_unknown_team_lookup_refuses() -> None:
    table = seed_table((1,))
    with pytest.raises(RefusalError) as caught:
        table.rating_of(9)
    assert caught.value.code == "elo_unknown_team"


def test_expected_score_exact_values() -> None:
    assert expected_bp(1_500_000, 1_500_000) == 5_000
    assert expected_bp(1_900_000, 1_500_000) == 9_091
    assert expected_bp(1_500_000, 1_900_000) == 909
    assert expected_bp(1_565_000, 1_500_000) == 5_925
    for diff in range(-800_000, 800_001, 37_000):
        pair = expected_bp(1_500_000 + diff, 1_500_000)
        mirror = expected_bp(1_500_000, 1_500_000 + diff)
        assert abs(pair + mirror - 10_000) <= 1


def test_config_validation() -> None:
    EloConfig().validate()
    for bad in (EloConfig(k_factor=0), EloConfig(home_advantage=-1),
                EloConfig(margin_weight_bp=10_001),
                EloConfig(provisional_multiplier_bp=9_999)):
        with pytest.raises(RefusalError) as caught:
            bad.validate()
        assert caught.value.code == "elo_config_range"
