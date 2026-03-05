"""Defibrillator readiness checks against plan board."""

from seasonline.medical_defibrillator_checks import (
    DefibcheckRow,
    defibcheck_board,
    defibcheck_summary,
)
from tests.factories import refusal_batch


def test_defibcheck_rates_binding_and_summary() -> None:
    board = defibcheck_board((
        DefibcheckRow("home end", 25, 22),
        DefibcheckRow("away end", 15, 17),
        DefibcheckRow("main stand", 11, 11),
    ))
    assert [line.defibcheck_line_rate_bp
            for line in board.defibcheck_lines] == [8800, 11333, 10000]
    assert [line.defibcheck_line_verdict
            for line in board.defibcheck_lines] == [
        'defibcheck_failed',
        'defibcheck_partial',
        'defibcheck_passed']
    assert board.defibcheck_binding == "away end"
    assert board.defibcheck_overall_bp == 9803
    assert board.defibcheck_total_variance == -1
    summary = defibcheck_summary(board)
    assert summary.defibcheck_summary_verdict == "defibcheck_summary_watch"
    assert summary.defibcheck_summary_binding == "away end"
    assert summary.defibcheck_summary_overall_bp == 9803


def test_defibcheck_refusals() -> None:
    with refusal_batch("defibcheck_refusals") as case:
        case("defibcheck_no_rows", lambda: defibcheck_board(()))
        case("defibcheck_count_negative",
             lambda: defibcheck_board((DefibcheckRow("probe", -1, 0),)))
        case("defibcheck_floor_range",
             lambda: defibcheck_board((DefibcheckRow("probe", 10, 5),),
                                    defibcheck_floor_bp=10001))
