"""Highlights turnaround against deadline board."""

from seasonline.broadcast_highlights_turnaround import (
    HighlightclockRow,
    highlightclock_board,
    highlightclock_summary,
)
from tests.factories import refusal_batch


def test_highlightclock_rates_binding_and_summary() -> None:
    board = highlightclock_board((
        HighlightclockRow("match edit", 60, 55),
        HighlightclockRow("interview edit", 30, 36),
        HighlightclockRow("package edit", 90, 90),
    ))
    assert [line.highlightclock_line_rate_bp
            for line in board.highlightclock_lines] == [9166, 12000, 10000]
    assert [line.highlightclock_line_verdict
            for line in board.highlightclock_lines] == [
        'highlightclock_early',
        'highlightclock_late',
        'highlightclock_ready']
    assert board.highlightclock_binding == "interview edit"
    assert board.highlightclock_overall_bp == 10055
    assert board.highlightclock_total_variance == 1
    summary = highlightclock_summary(board)
    assert summary.highlightclock_summary_verdict == "highlightclock_summary_strong"
    assert summary.highlightclock_summary_binding == "interview edit"
    assert summary.highlightclock_summary_overall_bp == 10055


def test_highlightclock_refusals() -> None:
    with refusal_batch("highlightclock_refusals") as case:
        case("highlightclock_no_rows", lambda: highlightclock_board(()))
        case("highlightclock_count_negative",
             lambda: highlightclock_board((HighlightclockRow("probe", -1, 0),)))
        case("highlightclock_floor_range",
             lambda: highlightclock_board((HighlightclockRow("probe", 10, 5),),
                                    highlightclock_floor_bp=10001))
