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
