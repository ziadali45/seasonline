import pytest

from seasonline.domain_standings import Scoring, compute_table
from seasonline.errors import RefusalError

TEAMS = [(1, "Alpha"), (2, "Beta"), (3, "Gamma"), (4, "Delta")]


def test_points_order_and_form() -> None:
    table = compute_table(TEAMS, [(1, 2, 2, 1), (3, 4, 1, 1), (1, 3, 0, 0)])
    assert [(line.name, line.points) for line in table] == [
        ("Alpha", 4), ("Gamma", 2), ("Delta", 1), ("Beta", 0),
    ]
    alpha = table[0]
    assert (alpha.played, alpha.won, alpha.drawn, alpha.lost) == (2, 1, 1, 0)
    assert (alpha.score_for, alpha.score_against, alpha.difference) == (2, 1, 1)
    assert alpha.form == ["W", "D"]


def test_head_to_head_beats_overall_difference() -> None:
    # Alpha and Beta both finish on 6 points.  Beta's overall difference is
    # far better, but Alpha won the head-to-head, so Alpha ranks first.
    results = [
        (1, 2, 1, 0),   # Alpha beat Beta
        (1, 3, 1, 0),   # Alpha beat Gamma
        (4, 1, 5, 0),   # Delta thrashed Alpha
        (2, 3, 6, 0),   # Beta thrashed Gamma
        (2, 4, 6, 0),   # Beta thrashed Delta
    ]
    table = compute_table(TEAMS, results)
    assert [line.name for line in table[:2]] == ["Alpha", "Beta"]
    assert table[0].difference < table[1].difference


def test_difference_then_scores_for_then_disciplinary() -> None:
    # Identical points and a drawn head-to-head: difference decides.
    table = compute_table(TEAMS, [(1, 2, 2, 2), (1, 3, 3, 0), (2, 4, 1, 0)])
    assert [line.name for line in table[:2]] == ["Alpha", "Beta"]
    # Identical everything except disciplinary points: fewer ranks first.
    table = compute_table(
        TEAMS, [(1, 2, 1, 1), (1, 3, 2, 0), (2, 4, 2, 0)],
        disciplinary={1: 5, 2: 2},
    )
    assert [line.name for line in table[:2]] == ["Beta", "Alpha"]


def test_deduction_moves_team_down() -> None:
    table = compute_table(
        TEAMS, [(1, 2, 3, 0), (3, 4, 1, 0)], deductions={1: 3}
    )
    assert table[0].name == "Gamma"
    alpha = next(line for line in table if line.name == "Alpha")
    assert alpha.points == 0 and alpha.deducted == 3


def test_custom_scoring_and_unknown_team() -> None:
    table = compute_table(
        TEAMS, [(1, 2, 1, 0), (3, 4, 2, 2)], scoring=Scoring(win=2, draw=1)
    )
    assert table[0].points == 2
    with pytest.raises(RefusalError, match="outside division"):
        compute_table(TEAMS, [(1, 99, 1, 0)])


def test_empty_results_name_order_stable() -> None:
    table = compute_table(TEAMS, [])
    assert [line.name for line in table] == ["Alpha", "Beta", "Delta", "Gamma"]
    assert all(line.played == 0 and line.points == 0 for line in table)


def test_season_outcomes_provisional_then_complete() -> None:
    from seasonline import domain_results, domain_scheduling, domain_standings
    from seasonline.repository import Repository
    from seasonline.store import Store
    from tests.factories import ACTOR, AT, league_setup

    store = Store.open(":memory:")
    try:
        repo = Repository(store)
        setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
        repo.update(
            "division", int(setup["division"]["id"]),
            {"promotion_places": 1, "relegation_places": 1},
            actor=ACTOR, at=AT,
        )
        fixtures = domain_scheduling.generate_round_robin(
            repo, division_id=int(setup["division"]["id"]),
            first_round_on="2026-09-05", kickoff_at="15:00",
            actor=ACTOR, at=AT, venue_id=int(setup["venue"]["id"]),
        )
        outcomes = domain_standings.season_outcomes(
            repo, int(setup["division"]["id"]), as_of="2026-09-01"
        )
        assert outcomes["complete"] is False
        assert outcomes["champion"] is None
        assert outcomes["fixtures_remaining"] == 6
        strength = {int(team["id"]): 4 - index
                    for index, team in enumerate(setup["teams"])}
        for fixture in fixtures:
            domain_results.record_result(
                repo, int(fixture["id"]),
                home_score=strength[int(fixture["home_team_id"])],
                away_score=strength[int(fixture["away_team_id"])],
                recorded_on=str(fixture["scheduled_on"]),
                actor=ACTOR, at=AT,
            )
        outcomes = domain_standings.season_outcomes(
            repo, int(setup["division"]["id"]), as_of="2026-10-01"
        )
        assert outcomes["complete"] is True
        assert outcomes["champion"] == "Alpha"
        assert outcomes["promoted"] == ["Alpha"]
        assert outcomes["relegated"] == ["Delta"]
        assert outcomes["fixtures_played"] == 6
    finally:
        store.close()
