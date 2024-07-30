"""School/exam blackout window engine tests."""

import random
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.youth_calendar import BlackoutWindow, YouthFixture, blackout_board
from tests.factories import assert_refusals

EXAMS = BlackoutWindow("Exams", date(2027, 5, 10), date(2027, 5, 21))
HOLIDAY = BlackoutWindow("Half term", date(2027, 5, 20), date(2027, 5, 28))


def _fixtures() -> list[YouthFixture]:
    youth_fixtures: list[YouthFixture] = [
        YouthFixture(1, "Under-14", date(2027, 5, 8), "Alpha U14", "Beta U14"),
        YouthFixture(2, "Under-14", date(2027, 5, 15), "Gamma U14", "Delta U14"),
        YouthFixture(3, "Under-16", date(2027, 5, 20), "Alpha U16", "Beta U16"),
        YouthFixture(4, "Under-16", date(2027, 6, 5), "Gamma U16", "Delta U16"),
    ]
    return youth_fixtures


def test_blackout_board_exact_hits_and_merged_days() -> None:
    board = blackout_board(_fixtures(), [EXAMS, HOLIDAY])
    assert (board.blackout_blocked, board.blackout_clear) == (2, 2)
    assert board.blackout_clear_basis_points == 5000
    assert board.blackout_merged_days == 19  # 10..28 May merged
    hits = {line.blackout_fixture_id: line.blackout_windows
            for line in board.blackout_lines}
    assert hits[2] == ("Exams",)
    assert hits[3] == ("Exams", "Half term")
    buffered = blackout_board(_fixtures(), [EXAMS], buffer_days=2)
    assert buffered.blackout_lines[0].blackout_status == "blocked"
    assert buffered.blackout_merged_days == 16


def test_blackout_refusals() -> None:
    fixture = _fixtures()[0]
    blackout_cases = (
        ("blackout_fixtures_empty", lambda: blackout_board([], [EXAMS])),
        ("blackout_windows_empty", lambda: blackout_board([fixture], [])),
        ("blackout_buffer_days", lambda: blackout_board(
            [fixture], [EXAMS], buffer_days=15)),
        ("blackout_window_name", lambda: blackout_board(
            [fixture], [EXAMS._replace(window_name=" ")])),
        ("blackout_window_span", lambda: blackout_board(
            [fixture], [EXAMS._replace(window_ends_on=date(2027, 5, 1))])),
        ("blackout_window_duplicate", lambda: blackout_board(
            [fixture], [EXAMS, EXAMS])),
        ("blackout_fixture_id", lambda: blackout_board(
            [fixture._replace(youth_fixture_id=0)], [EXAMS])),
        ("blackout_fixture_names", lambda: blackout_board(
            [fixture._replace(youth_home="")], [EXAMS])),
        ("blackout_fixture_duplicate", lambda: blackout_board(
            [fixture, fixture], [EXAMS])),
    )
    assert_refusals(blackout_cases, InputError)


def test_blackout_property_partition() -> None:
    rng = random.Random(909001)
    for blackout_trial in range(100):
        fixtures = [YouthFixture(
            index + 1, "Under-14",
            date(2027, 1, 1) + timedelta(days=rng.randint(0, 180)),
            f"H{blackout_trial}-{index}", f"A{blackout_trial}-{index}")
            for index in range(rng.randint(1, 14))]
        judged = blackout_board(fixtures, [EXAMS, HOLIDAY], buffer_days=1)
        assert judged.blackout_blocked + judged.blackout_clear == len(fixtures)
        assert judged.blackout_merged_days == 21


def test_season_exam_blackout_board(repo, setup) -> None:
    from seasonline.youth_adapters import season_exam_blackout
    from tests.factories import make_division, make_fixture, make_team

    blackout_division = make_division(
        repo, int(setup["season"]["id"]), name="Under-15", tier=3,
        min_age=12, max_age=14)
    youth_teams = [make_team(repo, int(blackout_division["id"]), name)
                   for name in ("Alpha U14", "Beta U14")]
    make_fixture(repo, setup, division_id=int(blackout_division["id"]),
                 home_team_id=int(youth_teams[0]["id"]),
                 away_team_id=int(youth_teams[1]["id"]),
                 scheduled_on="2027-05-15")
    board = season_exam_blackout(
        repo, int(setup["season"]["id"]), as_of="2027-05-01",
        exam_starts_on="2027-05-10", exam_ends_on="2027-05-21")
    assert (board["blocked"], board["clear"]) == (1, 0)
    assert board["fixtures"][0]["windows"] == ["Exams"]


def test_season_exam_blackout_cli_refusal(capsys, demo_db: str) -> None:
    from tests.factories import cli_fails

    output = cli_fails(capsys, demo_db, 1, "season", "exam-blackout",
                       "--season-id", "1", "--as-of", "2026-09-02",
                       "--exam-starts-on", "2027-05-10",
                       "--exam-ends-on", "2027-05-21")
    assert "blackout_no_youth_fixtures" in output
