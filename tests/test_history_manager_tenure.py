"""Manager tenure against contract plan board."""

from seasonline.history_manager_tenure import (
    TenureclockRow,
    tenureclock_board,
    tenureclock_summary,
)
from tests.factories import refusal_batch


def test_tenureclock_rates_binding_and_summary() -> None:
    board = tenureclock_board((
        TenureclockRow("founding managers", 36, 30),
        TenureclockRow("expansion managers", 36, 40),
        TenureclockRow("modern managers", 36, 36),
    ))
    assert [line.tenureclock_line_rate_bp
            for line in board.tenureclock_lines] == [8333, 11111, 10000]
    assert [line.tenureclock_line_verdict
            for line in board.tenureclock_lines] == [
        'tenureclock_early_exit',
        'tenureclock_overrun',
        'tenureclock_completed']
    assert board.tenureclock_binding == "expansion managers"
    assert board.tenureclock_overall_bp == 9814
    assert board.tenureclock_total_variance == -2
    summary = tenureclock_summary(board)
    assert summary.tenureclock_summary_verdict == "tenureclock_summary_watch"
    assert summary.tenureclock_summary_binding == "expansion managers"
    assert summary.tenureclock_summary_overall_bp == 9814


def test_tenureclock_refusals() -> None:
    with refusal_batch("tenureclock_refusals") as case:
        case("tenureclock_no_rows", lambda: tenureclock_board(()))
        case("tenureclock_count_negative",
             lambda: tenureclock_board((TenureclockRow("probe", -1, 0),)))
        case("tenureclock_floor_range",
             lambda: tenureclock_board((TenureclockRow("probe", 10, 5),),
                                    tenureclock_floor_bp=10001))
