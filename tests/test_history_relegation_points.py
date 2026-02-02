"""Relegation safety margin by season band board."""

from seasonline.history_relegation_points import (
    SafetymarginRow,
    safetymargin_board,
    safetymargin_summary,
)
from tests.factories import refusal_batch


def test_safetymargin_rates_binding_and_summary() -> None:
    board = safetymargin_board((
        SafetymarginRow("low band", 40, 16),
        SafetymarginRow("mid band", 40, 24),
        SafetymarginRow("high band", 40, 34),
    ))
    assert [line.safetymargin_line_rate_bp
            for line in board.safetymargin_lines] == [4000, 6000, 8500]
    assert [line.safetymargin_line_verdict
            for line in board.safetymargin_lines] == [
        'safetymargin_tight',
        'safetymargin_safe',
        'safetymargin_safe']
    assert board.safetymargin_binding == "low band"
    assert board.safetymargin_overall_bp == 6166
    assert board.safetymargin_total_failed == 46
    summary = safetymargin_summary(board)
    assert summary.safetymargin_summary_verdict == "safetymargin_summary_strong"
    assert summary.safetymargin_summary_binding == "low band"
    assert summary.safetymargin_summary_overall_bp == 6166


def test_safetymargin_refusals() -> None:
    with refusal_batch("safetymargin_refusals") as case:
        case("safetymargin_no_rows", lambda: safetymargin_board(()))
        case("safetymargin_count_negative",
             lambda: safetymargin_board((SafetymarginRow("probe", -1, 0),)))
        case("safetymargin_floor_range",
             lambda: safetymargin_board((SafetymarginRow("probe", 10, 5),),
                                    safetymargin_floor_bp=10001))
