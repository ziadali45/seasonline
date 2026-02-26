"""Dugout seating provision against plan board."""

from seasonline.matchday_dugout_seating import (
    DugoutseatRow,
    dugoutseat_board,
    dugoutseat_summary,
)
from tests.factories import refusal_batch


def test_dugoutseat_rates_binding_and_summary() -> None:
    board = dugoutseat_board((
        DugoutseatRow("home end", 19, 16),
        DugoutseatRow("away end", 15, 17),
        DugoutseatRow("main stand", 17, 17),
    ))
    assert [line.dugoutseat_line_rate_bp
            for line in board.dugoutseat_lines] == [8421, 11333, 10000]
    assert [line.dugoutseat_line_verdict
            for line in board.dugoutseat_lines] == [
        'dugoutseat_missing',
        'dugoutseat_short',
        'dugoutseat_fitted']
    assert board.dugoutseat_binding == "away end"
    assert board.dugoutseat_overall_bp == 9803
    assert board.dugoutseat_total_variance == -1
    summary = dugoutseat_summary(board)
    assert summary.dugoutseat_summary_verdict == "dugoutseat_summary_watch"
    assert summary.dugoutseat_summary_binding == "away end"
    assert summary.dugoutseat_summary_overall_bp == 9803


def test_dugoutseat_refusals() -> None:
    with refusal_batch("dugoutseat_refusals") as case:
        case("dugoutseat_no_rows", lambda: dugoutseat_board(()))
        case("dugoutseat_count_negative",
             lambda: dugoutseat_board((DugoutseatRow("probe", -1, 0),)))
        case("dugoutseat_floor_range",
             lambda: dugoutseat_board((DugoutseatRow("probe", 10, 5),),
                                    dugoutseat_floor_bp=10001))
