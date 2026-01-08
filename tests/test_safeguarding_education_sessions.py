"""Safeguarding education session completion board."""

from seasonline.safeguarding_education_sessions import (
    EducationcoverRow,
    educationcover_board,
    educationcover_summary,
)
from tests.factories import refusal_batch


def test_educationcover_rates_binding_and_summary() -> None:
    board = educationcover_board((
        EducationcoverRow("player sessions", 40, 38),
        EducationcoverRow("parent sessions", 24, 19),
        EducationcoverRow("staff sessions", 30, 29),
    ))
    assert [line.educationcover_line_rate_bp
            for line in board.educationcover_lines] == [9500, 7916, 9666]
    assert [line.educationcover_line_verdict
            for line in board.educationcover_lines] == [
        'educationcover_complete',
        'educationcover_patchy',
        'educationcover_complete']
    assert board.educationcover_binding == "parent sessions"
    assert board.educationcover_overall_bp == 9148
    assert board.educationcover_total_failed == 8
    summary = educationcover_summary(board)
    assert summary.educationcover_summary_verdict == "educationcover_summary_strong"
    assert summary.educationcover_summary_binding == "parent sessions"
    assert summary.educationcover_summary_overall_bp == 9148


def test_educationcover_refusals() -> None:
    with refusal_batch("educationcover_refusals") as case:
        case("educationcover_no_rows", lambda: educationcover_board(()))
        case("educationcover_count_negative",
             lambda: educationcover_board((EducationcoverRow("probe", -1, 0),)))
        case("educationcover_floor_range",
             lambda: educationcover_board((EducationcoverRow("probe", 10, 5),),
                                    educationcover_floor_bp=10001))
