"""Season simulation: seeded determinism and fate accounting."""

import pytest

from seasonline.errors import RefusalError
from seasonline.season_simulation import SimFixture, simulate_season

FIXTURES = (SimFixture(1, 2, 1800, 900), SimFixture(3, 4, 1200, 1200),
            SimFixture(1, 3, 1600, 1000), SimFixture(2, 4, 1100, 1300),
            SimFixture(1, 4, 1700, 800), SimFixture(2, 3, 1000, 1400))


def test_simulation_is_seeded_and_accounts() -> None:
    first = simulate_season(FIXTURES, runs=400, seed=7, relegation_places=1)
    second = simulate_season(FIXTURES, runs=400, seed=7, relegation_places=1)
    assert first == second
    assert sum(row.title_bp for row in first) >= 9_900
    assert sum(row.relegation_bp for row in first) >= 9_900
    favourite = max(first, key=lambda row: row.title_bp)
    assert favourite.team_id == 1
    assert favourite.mean_points_milli > 4_000
    for row in first:
        assert 1 <= row.best_position <= row.worst_position <= 4


def test_simulation_starting_points_matter() -> None:
    outlook = simulate_season(FIXTURES, starting_points=((4, 30),),
                              runs=200, seed=3, relegation_places=1)
    leader = next(row for row in outlook if row.team_id == 4)
    assert leader.title_bp == 10_000
    assert leader.best_position == leader.worst_position == 1


@pytest.mark.parametrize("kwargs,code", [
    ({"runs": 0}, "sim_runs_range"),
    ({"runs": 20_001}, "sim_runs_range"),
    ({"relegation_places": 4}, "sim_relegation_range"),
    ({"starting_points": ((9, 3),)}, "sim_unknown_team"),
    ({"starting_points": ((1, -1),)}, "sim_points_negative"),
])
def test_simulation_refusals(kwargs, code) -> None:
    with pytest.raises(RefusalError) as caught:
        simulate_season(FIXTURES, **kwargs)
    assert caught.value.code == code


def test_simulation_fixture_refusals() -> None:
    for fixtures, code in (((), "sim_no_fixtures"),
                           ((SimFixture(1, 1, 1000, 1000),), "sim_same_team"),
                           ((SimFixture(1, 2, 0, 1000),), "sim_expected_range")):
        with pytest.raises(RefusalError) as caught:
            simulate_season(fixtures)
        assert caught.value.code == code
