"""Integrity boards: discipline anomaly against the season median."""

from seasonline.errors import InputError
from seasonline.integrity_boards import DisciplineFact, discipline_lines
from tests.factories import assert_refusals


def test_discipline_lines_flag_anomaly_backlog_and_points() -> None:
    watch_board = discipline_lines((
        DisciplineFact("Alpha", 8, 5, 3, 3, 15000, 10),
        DisciplineFact("Beta", 2, 2, 0, 0, 2000, 10),
        DisciplineFact("Gamma", 1, 1, 0, 0, 0, 10),
        DisciplineFact("Delta", 2, 0, 2, 0, 0, 10),
    ))
    assert [row.disc_subject for row in watch_board] == [
        "Alpha", "Delta", "Beta", "Gamma"]
    watch_alpha = watch_board[0]
    assert watch_alpha.disc_flags == ("case_anomaly", "open_backlog", "points_deducted")
    assert watch_alpha.disc_median_cases == 2
    assert watch_alpha.disc_share_basis_points == 6153
    assert watch_alpha.disc_cases_per_fixture_bp == 8000
    assert watch_board[1].disc_flags == ("open_backlog",)
    assert watch_board[2].disc_verdict == "routine"


def test_discipline_lines_refuse_malformed_facts() -> None:
    watch_fact = DisciplineFact("Alpha", 2, 1, 1)
    assert_refusals((
        ("watch_discipline_empty", lambda: discipline_lines(())),
        ("watch_discipline_floor",
         lambda: discipline_lines((watch_fact,), min_cases=0)),
        ("watch_discipline_multiple",
         lambda: discipline_lines((watch_fact,), anomaly_bp=9999)),
        ("watch_discipline_open",
         lambda: discipline_lines((watch_fact,), open_floor=0)),
        ("watch_discipline_names",
         lambda: discipline_lines((watch_fact._replace(disc_subject=" "),))),
        ("watch_discipline_duplicate",
         lambda: discipline_lines((watch_fact, watch_fact))),
        ("watch_discipline_counts",
         lambda: discipline_lines((watch_fact._replace(disc_open=5),))),
    ), InputError)
