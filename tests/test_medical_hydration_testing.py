"""Hydration testing completion against plan board."""

from seasonline.medical_hydration_testing import (
    HydrationcheckRow,
    hydrationcheck_board,
    hydrationcheck_summary,
)
from tests.factories import refusal_batch


def test_hydrationcheck_rates_binding_and_summary() -> None:
    board = hydrationcheck_board((
        HydrationcheckRow("first team", 28, 25),
        HydrationcheckRow("reserve team", 15, 17),
        HydrationcheckRow("academy team", 8, 8),
    ))
    assert [line.hydrationcheck_line_rate_bp
            for line in board.hydrationcheck_lines] == [8928, 11333, 10000]
    assert [line.hydrationcheck_line_verdict
            for line in board.hydrationcheck_lines] == [
        'hydrationcheck_missed',
        'hydrationcheck_partial',
        'hydrationcheck_complete']
    assert board.hydrationcheck_binding == "reserve team"
    assert board.hydrationcheck_overall_bp == 9803
    assert board.hydrationcheck_total_variance == -1
    summary = hydrationcheck_summary(board)
    assert summary.hydrationcheck_summary_verdict == "hydrationcheck_summary_watch"
    assert summary.hydrationcheck_summary_binding == "reserve team"
    assert summary.hydrationcheck_summary_overall_bp == 9803


def test_hydrationcheck_refusals() -> None:
    with refusal_batch("hydrationcheck_refusals") as case:
        case("hydrationcheck_no_rows", lambda: hydrationcheck_board(()))
        case("hydrationcheck_count_negative",
             lambda: hydrationcheck_board((HydrationcheckRow("probe", -1, 0),)))
        case("hydrationcheck_floor_range",
             lambda: hydrationcheck_board((HydrationcheckRow("probe", 10, 5),),
                                    hydrationcheck_floor_bp=10001))
