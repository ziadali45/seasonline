
from seasonline.domain_standings import Scoring, compute_table
from tests.factories import (
    counted_results,
    dispute_result,
    record_result,
    refused,
    season_outcomes,
    void_result,
)

TEAMS = [(1, "Alpha"), (2, "Beta"), (3, "Gamma"), (4, "Delta")]


def test_points_order_and_form() -> None:
    test_table = compute_table(TEAMS, [(1, 2, 2, 1), (3, 4, 1, 1), (1, 3, 0, 0)])
    assert [(test_line.name, test_line.points) for test_line in test_table] == [
        ("Alpha", 4), ("Gamma", 2), ("Delta", 1), ("Beta", 0),
    ]
    test_alpha = test_table[0]
    assert (test_alpha.played, test_alpha.won, test_alpha.drawn, test_alpha.lost) == (2, 1, 1, 0)
    assert (test_alpha.score_for, test_alpha.score_against, test_alpha.difference) == (2, 1, 1)
    assert test_alpha.form == ["W", "D"]


def test_head_to_head_beats_overall_difference() -> None:
    # Alpha and Beta both finish on 6 points.  Beta's overall difference is
    # far better, but Alpha won the head-to-head, so Alpha ranks first.
    test_results = [
        (1, 2, 1, 0),   # Alpha beat Beta
        (1, 3, 1, 0),   # Alpha beat Gamma
        (4, 1, 5, 0),   # Delta thrashed Alpha
        (2, 3, 6, 0),   # Beta thrashed Gamma
        (2, 4, 6, 0),   # Beta thrashed Delta
    ]
    test_table = compute_table(TEAMS, test_results)
    assert [test_line.name for test_line in test_table[:2]] == ["Alpha", "Beta"]
    assert test_table[0].difference < test_table[1].difference


def test_difference_then_scores_for_then_disciplinary() -> None:
    # Identical points and a drawn head-to-head: difference decides.
    test_table = compute_table(TEAMS, [(1, 2, 2, 2), (1, 3, 3, 0), (2, 4, 1, 0)])
    assert [test_line.name for test_line in test_table[:2]] == ["Alpha", "Beta"]
    # Identical everything except disciplinary points: fewer ranks first.
    test_table = compute_table(TEAMS, [(1, 2, 1, 1), (1, 3, 2, 0), (2, 4, 2, 0)],
        disciplinary={1: 5, 2: 2},
    )
    assert [test_line.name for test_line in test_table[:2]] == ["Beta", "Alpha"]


def test_deduction_moves_team_down() -> None:
    test_table = compute_table(TEAMS, [(1, 2, 3, 0), (3, 4, 1, 0)], deductions={1: 3}
    )
    assert test_table[0].name == "Gamma"
    test_alpha = next(test_line for test_line in test_table if test_line.name == "Alpha")
    assert test_alpha.points == 0 and test_alpha.deducted == 3


def test_custom_scoring_and_unknown_team() -> None:
    test_table = compute_table(TEAMS, [(1, 2, 1, 0), (3, 4, 2, 2)], scoring=Scoring(win=2, draw=1)
    )
    assert test_table[0].points == 2
    with refused("standings_team_outside_division", message="outside division"):
        compute_table(TEAMS, [(1, 99, 1, 0)])


def test_empty_results_name_order_stable() -> None:
    test_table = compute_table(TEAMS, [])
    assert [test_line.name for test_line in test_table] == ["Alpha", "Beta", "Delta", "Gamma"]
    assert all(test_line.played == 0 and test_line.points == 0 for test_line in test_table)


def test_season_outcomes_provisional_then_complete() -> None:
    from seasonline.repository import Repository
    from seasonline.store import Store
    from tests.factories import ACTOR, AT, division_id, league_setup, round_robin

    with Store.open(":memory:") as test_store:
        test_repo = Repository(test_store)
        test_setup = league_setup(test_repo, ("Alpha", "Beta", "Gamma", "Delta"))
        test_repo.update("division", division_id(test_setup),
            {"promotion_places": 1, "relegation_places": 1}, actor=ACTOR, at=AT,
        )
        test_fixtures = round_robin(test_repo, test_setup)
        test_outcomes = season_outcomes(test_repo, test_setup, "2026-09-01")
        assert test_outcomes["complete"] is False
        assert test_outcomes["champion"] is None
        assert test_outcomes["fixtures_remaining"] == 6
        test_strength = {int(test_team["id"]): 4 - test_index
                    for test_index, test_team in enumerate(test_setup["teams"])}
        for test_calendar_fixture in test_fixtures:
            record_result(
                test_repo, test_calendar_fixture,
                test_strength[int(test_calendar_fixture["home_team_id"])],
                test_strength[int(test_calendar_fixture["away_team_id"])],
                recorded_on=str(test_calendar_fixture["scheduled_on"]))
        test_outcomes = season_outcomes(test_repo, test_setup, "2026-10-01")
        assert test_outcomes["complete"] is True
        assert test_outcomes["champion"] == "Alpha"
        assert test_outcomes["promoted"] == ["Alpha"]
        assert test_outcomes["relegated"] == ["Delta"]
        assert test_outcomes["fixtures_played"] == 6


def test_counted_results_excludes_void_and_future(repo, setup, fixture) -> None:
    from seasonline import domain_standings
    from tests.factories import record_result
    assert counted_results(repo, setup, "2026-09-04") == []
    test_result = record_result(repo, fixture, 2, 1)
    test_rows = counted_results(repo, setup, "2026-09-05")
    assert [(test_row["fixture_id"], test_row["result_status"], test_row["fixture_status"])
            for test_row in test_rows] == [(fixture["id"], "recorded", "played")]
    assert domain_standings.result_tuples(test_rows) == [
        (int(fixture["home_team_id"]), int(fixture["away_team_id"]), 2, 1)]
    dispute_result(repo, test_result, "score queried by away captain")
    test_disputed = counted_results(repo, setup, "2026-09-05")
    assert [test_row["result_status"] for test_row in test_disputed] == ["disputed"]
    void_result(repo, test_result, "fixture was a friendly, not league")
    assert counted_results(repo, setup, "2026-09-05") == []


def test_scoring_of_and_table_cell_refusals(repo, setup) -> None:
    from seasonline import domain_standings
    from tests.factories import division_id

    test_division, test_season = domain_standings.division_season(
        repo, division_id(setup))
    assert test_division["name"] == "Premier" and test_season["name"] == "2026-27"
    assert domain_standings.scoring_of(test_season) == Scoring(win=3, draw=1, loss=0)
    assert domain_standings.table_cell({"points": 7}, "points") == 7
    for test_bad in (True, "7", 7.0, None):
        with refused("standings_row_type", message="not an integer"):
            domain_standings.table_cell({"points": test_bad}, "points")


def test_archived_team_with_results_stays_in_table(repo) -> None:
    from seasonline.domain_standings import standings
    from tests.factories import ACTOR, AT, league_setup, make_fixture

    setup = league_setup(repo)
    fixture = make_fixture(repo, setup)
    record_result(repo, fixture, 2, 1)
    beta = setup["teams"][1]
    repo.transition("team", int(beta["id"]), "archived", actor=ACTOR, at=AT)
    table = standings(repo, int(setup["division"]["id"]), as_of="2026-09-30")
    assert [row["team"] for row in table] == ["Alpha", "Beta"]


def test_mini_scored_breaks_tie_before_overall_difference() -> None:
    # Cycle: all on 3 mini points; Alpha/Beta mini difference +1,
    # Beta scored more in the mini-league.  Alpha's 10-0 outside win
    # (points deducted back to a tie) must not outrank mini scored:
    # the table key matches head_to_head_order exactly.
    results = [(1, 2, 2, 0), (2, 3, 3, 0), (3, 1, 1, 0), (1, 4, 10, 0)]
    table = compute_table(TEAMS, results, deductions={1: 3})
    assert [line.team_id for line in table[:3]] == [2, 1, 3]
