"""Matchday reporting views: exact boards, refusals and properties."""

import random

from seasonline.errors import InputError
from seasonline.matchday_reporting import MatchdayFixtureFacts, assess_matchday_board
from tests.factories import assert_refusals


def _facts(fixture_id: int, kickoff: str = "15:00", status: str = "scheduled",
           sheets: int = 2, officials: int = 1,
           booked: bool = True) -> MatchdayFixtureFacts:
    return MatchdayFixtureFacts(fixture_id, kickoff, status, sheets,
                                officials, booked)


def test_matchday_board_exact_readiness() -> None:
    board = assess_matchday_board(fixtures=(
        _facts(3, "17:00", sheets=1, officials=0, booked=False),
        _facts(1, "15:00"),
        _facts(2, "15:00", status="played", sheets=0, officials=0,
               booked=False),
        _facts(4, "19:00", officials=2)))
    assert [(line.board_fixture_id, line.readiness_state)
            for line in board.fixture_lines] == [
                (1, "ready"), (2, "already_played"), (3, "blocked"),
                (4, "ready")]
    assert board.ready_fixture_ids == (1, 4)
    assert board.blocked_fixture_ids == (3,)
    assert board.readiness_basis_points == 6666
    assert board.blockers == ("sheets_locked:3:1/2",
                              "officials_confirmed:3:0/1",
                              "venue_unbooked:3")
    assert not board.ok


def test_matchday_board_refusals_and_property() -> None:
    board_cases = (
        ("matchday_officials", lambda: assess_matchday_board(
            fixtures=(), required_officials=-1)),
        ("matchday_sheets", lambda: assess_matchday_board(
            fixtures=(_facts(1, sheets=3),))),
        ("matchday_confirmed", lambda: assess_matchday_board(
            fixtures=(_facts(1, officials=-1),))),
    )
    assert_refusals(board_cases, InputError)
    empty_board = assess_matchday_board(fixtures=())
    assert empty_board.ok and empty_board.readiness_basis_points == 0
    board_rng = random.Random(20261229)
    for _board_trial in range(150):
        rows = tuple(_facts(
            index + 1, f"{board_rng.randint(9, 20):02d}:00",
            status=board_rng.choice(("scheduled", "confirmed", "played")),
            sheets=board_rng.randint(0, 2),
            officials=board_rng.randint(0, 3),
            booked=board_rng.choice((True, False)))
            for index in range(board_rng.randint(0, 8)))
        judged = assess_matchday_board(fixtures=rows, required_officials=2)
        unplayed = [row for row in rows if row.fixture_status != "played"]
        assert len(judged.ready_fixture_ids) + len(
            judged.blocked_fixture_ids) == len(unplayed)
        assert 0 <= judged.readiness_basis_points <= 10000
        for line in judged.fixture_lines:
            assert (line.readiness_state == "blocked") == bool(
                line.fixture_blockers)


def test_matchday_board_domain_rows(repo, setup) -> None:
    from seasonline.matchday_reporting import matchday_board
    from tests.factories import make_fixture

    fixture_row = make_fixture(repo, setup)
    board = matchday_board(repo, on="2026-09-05")
    assert board["on"] == "2026-09-05"
    assert board["blocked_fixture_ids"] == [int(fixture_row["id"])]
    assert board["ready_fixture_ids"] == []
    line = board["fixtures"][0]
    assert line["home_team"] == "Alpha" and line["away_team"] == "Beta"
    assert line["state"] == "blocked"
    assert f"sheets_locked:{fixture_row['id']}:0/2" in line["blockers"]
    other_day = matchday_board(repo, on="2026-09-06",
                               division_id=int(setup["division"]["id"]))
    assert other_day["fixtures"] == []
    assert other_day["readiness_basis_points"] == 0


def test_matchday_scoring_exact_summary() -> None:
    from seasonline.matchday_reporting import (
        MatchdayResultFacts,
        assess_matchday_scoring,
    )

    scoring = assess_matchday_scoring(results=(
        MatchdayResultFacts(1, 3, 0, 120, True),
        MatchdayResultFacts(2, 1, 1, None, True),
        MatchdayResultFacts(3, 0, 2, 80, False),
        MatchdayResultFacts(4, 0, 0, 50, True)))
    assert (scoring.matches_recorded, scoring.home_wins) == (4, 1)
    assert (scoring.draws, scoring.away_wins) == (2, 1)
    assert (scoring.home_goals, scoring.away_goals) == (4, 3)
    assert scoring.clean_sheets == 4  # 1 + 0 + 1 + 2 across the four results
    assert scoring.biggest_margin == 3
    assert (scoring.total_attendance, scoring.attendance_counted) == (250, 3)
    assert scoring.goals_per_match_basis_points == 17500
    assert scoring.unverified_fixture_ids == (3,)
    assert scoring.blockers == ("result_unverified:3",)


def test_matchday_scoring_refusals_and_property() -> None:
    from seasonline.matchday_reporting import (
        MatchdayResultFacts,
        assess_matchday_scoring,
    )

    scoring_cases = (
        ("scoring_home_score", lambda: assess_matchday_scoring(
            results=(MatchdayResultFacts(1, -1, 0, None, True),))),
        ("scoring_away_score", lambda: assess_matchday_scoring(
            results=(MatchdayResultFacts(1, 0, -2, None, True),))),
        ("scoring_attendance", lambda: assess_matchday_scoring(
            results=(MatchdayResultFacts(1, 1, 0, -5, True),))),
    )
    assert_refusals(scoring_cases, InputError)
    scoring_rng = random.Random(20261230)
    for _scoring_trial in range(150):
        rows = tuple(MatchdayResultFacts(
            index + 1, scoring_rng.randint(0, 5), scoring_rng.randint(0, 5),
            scoring_rng.choice((None, scoring_rng.randint(0, 500))),
            scoring_rng.choice((True, False)))
            for index in range(scoring_rng.randint(0, 10)))
        judged = assess_matchday_scoring(results=rows)
        assert judged.home_wins + judged.draws + judged.away_wins == len(rows)
        assert judged.home_goals == sum(row.home_score for row in rows)
        assert len(judged.unverified_fixture_ids) == sum(
            1 for row in rows if not row.result_verified)


def test_matchday_scoring_domain_board(repo, setup) -> None:
    from seasonline.matchday_reporting import matchday_scoring
    from tests.factories import make_fixture, record_result

    played = make_fixture(repo, setup)
    record_result(repo, played, 2, 0, attendance=90)
    board = matchday_scoring(repo, on="2026-09-05")
    assert board["matches_recorded"] == 1
    assert (board["home_wins"], board["home_goals"]) == (1, 2)
    assert board["average_attendance"] == 90
    assert board["unverified_fixture_ids"] == [int(played["id"])]
    empty_scoring = matchday_scoring(repo, on="2026-09-06")
    assert empty_scoring["matches_recorded"] == 0
    assert empty_scoring["average_attendance"] is None


def test_team_workload_exact_congestion() -> None:
    from seasonline.matchday_reporting import assess_team_workload

    workload = assess_team_workload(
        as_of="2026-09-01", window_days=14, min_rest_days=3,
        fixture_dates=("2026-09-20", "2026-09-05", "2026-09-07",
                       "2026-09-12"))
    assert workload.fixtures_in_window == 3
    assert workload.shortest_rest_days == 2
    assert workload.congested_pairs == 1
    assert workload.next_fixture_on == "2026-09-05"
    assert workload.blockers == ("team_fixture_congestion",)
    calm = assess_team_workload(as_of="2026-09-01", fixture_dates=())
    assert calm.fixtures_in_window == 0 and calm.next_fixture_on is None
    assert calm.ok


def test_team_workload_refusals_and_property() -> None:
    from seasonline.matchday_reporting import assess_team_workload

    workload_cases = (
        ("workload_window", lambda: assess_team_workload(
            as_of="2026-09-01", fixture_dates=(), window_days=0)),
        ("workload_rest", lambda: assess_team_workload(
            as_of="2026-09-01", fixture_dates=(), min_rest_days=-1)),
    )
    assert_refusals(workload_cases, InputError)
    workload_rng = random.Random(20270105)
    for _workload_trial in range(120):
        dates = tuple(
            f"2026-09-{workload_rng.randint(1, 28):02d}"
            for _ in range(workload_rng.randint(0, 8)))
        judged = assess_team_workload(as_of="2026-09-01", fixture_dates=dates)
        assert judged.fixtures_in_window <= len(dates)
        assert (judged.congested_pairs > 0) == bool(judged.blockers)


def test_team_workload_domain_board(repo, setup) -> None:
    from seasonline.matchday_reporting import team_workload
    from tests.factories import make_fixture

    make_fixture(repo, setup)  # first workload fixture
    make_fixture(repo, setup, round_number=2, scheduled_on="2026-09-08")
    board = team_workload(repo, int(setup["teams"][0]["id"]),
                          as_of="2026-09-01")  # workload reading date
    assert board["team"] == "Alpha"
    assert board["fixtures_in_window"] == 2
    assert board["shortest_rest_days"] == 3
    assert board["next_fixture_on"] == "2026-09-05"
