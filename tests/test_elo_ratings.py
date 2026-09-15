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


def test_apply_result_home_win_exact() -> None:
    from seasonline.elo_ratings import EloResult, apply_result

    table = seed_table((1, 2))
    after = apply_result(table, EloResult(1, 2, 2, 0))
    # Expected 5925bp, actual 10000, provisional K 64000, margin x1.25:
    # 64000 * 4075 * 12500 / 1e8 = 32600 exactly.
    assert after.rating_of(1) == 1_500_000 + 32_600
    assert after.rating_of(2) == 1_500_000 - 32_600
    assert after.played_of(1) == after.played_of(2) == 1


def test_apply_result_draw_and_neutral() -> None:
    from seasonline.elo_ratings import EloResult, apply_result

    table = seed_table((1, 2))
    drawn = apply_result(table, EloResult(1, 2, 1, 1))
    assert drawn.rating_of(1) < 1_500_000 < drawn.rating_of(2)
    neutral = apply_result(table, EloResult(1, 2, 1, 1, neutral_venue=True))
    assert neutral.rating_of(1) == neutral.rating_of(2) == 1_500_000


def test_apply_result_refusals_and_weight() -> None:
    from seasonline.elo_ratings import EloResult, apply_result

    table = seed_table((1, 2))
    for result, code in ((EloResult(1, 1, 1, 0), "elo_same_team"),
                         (EloResult(1, 2, -1, 0), "elo_goals"),
                         (EloResult(1, 2, 1, 0, weight_bp=0), "elo_weight_range"),
                         (EloResult(1, 9, 1, 0), "elo_unknown_team")):
        with pytest.raises(RefusalError) as caught:
            apply_result(table, result)
        assert caught.value.code == code
    half = apply_result(table, EloResult(1, 2, 1, 0, weight_bp=5_000))
    full = apply_result(table, EloResult(1, 2, 1, 0))
    assert (full.rating_of(1) - 1_500_000) == 2 * (half.rating_of(1) - 1_500_000)


def test_regress_to_mean_exact() -> None:
    from seasonline.elo_ratings import EloResult, apply_result, regress_to_mean

    table = seed_table((1, 2, 3), ((1, 1_900_000), (2, 1_500_000), (3, 1_100_000)))
    regressed = regress_to_mean(table)
    assert regressed.ratings == ((1, 1_800_000), (2, 1_500_000), (3, 1_200_000))
    played = apply_result(table, EloResult(1, 2, 1, 0))
    assert regress_to_mean(played).played_of(1) == 0


def test_apply_results_order_and_movement() -> None:
    from seasonline.elo_ratings import EloResult, apply_results, rating_movement

    table = seed_table((1, 2, 3))
    after = apply_results(table, (EloResult(1, 2, 3, 0), EloResult(3, 1, 1, 0)))
    moves = rating_movement(table, after)
    assert moves[0][1] > 0 > moves[-1][1]
    assert sum(move for _team, move in moves) == 0
    with pytest.raises(RefusalError):
        rating_movement(table, seed_table((1, 2)))


def test_strength_bands() -> None:
    from seasonline.elo_ratings import strength_band

    assert strength_band(2_000_000) == "elite"
    assert strength_band(1_799_999) == "above_average"
    assert strength_band(1_500_000) == "average"
    assert strength_band(800_000) == "developing"
    with pytest.raises(RefusalError):
        strength_band(2_600_001)
