"""Steward radio check completion against plan board."""

from seasonline.matchday_radio_checks import (
    RadiocheckRow,
    radiocheck_board,
    radiocheck_summary,
)
from tests.factories import refusal_batch


def test_radiocheck_rates_binding_and_summary() -> None:
    board = radiocheck_board((
        RadiocheckRow("first team", 28, 25),
        RadiocheckRow("reserve team", 15, 17),
        RadiocheckRow("academy team", 14, 14),
    ))
    assert [line.radiocheck_line_rate_bp
            for line in board.radiocheck_lines] == [8928, 11333, 10000]
    assert [line.radiocheck_line_verdict
            for line in board.radiocheck_lines] == [
        'radiocheck_failed',
        'radiocheck_partial',
        'radiocheck_passed']
    assert board.radiocheck_binding == "reserve team"
    assert board.radiocheck_overall_bp == 9824
    assert board.radiocheck_total_variance == -1
    summary = radiocheck_summary(board)
    assert summary.radiocheck_summary_verdict == "radiocheck_summary_watch"
    assert summary.radiocheck_summary_binding == "reserve team"
    assert summary.radiocheck_summary_overall_bp == 9824


def test_radiocheck_refusals() -> None:
    with refusal_batch("radiocheck_refusals") as case:
        case("radiocheck_no_rows", lambda: radiocheck_board(()))
        case("radiocheck_count_negative",
             lambda: radiocheck_board((RadiocheckRow("probe", -1, 0),)))
        case("radiocheck_floor_range",
             lambda: radiocheck_board((RadiocheckRow("probe", 10, 5),),
                                    radiocheck_floor_bp=10001))
