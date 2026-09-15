"""Transfer fee amortisation cover by cohort board."""

from seasonline.finance_transfer_amortisation import (
    AmortcoverRow,
    amortcover_board,
    amortcover_summary,
)
from tests.factories import board_refusals


def test_amortcover_rates_binding_and_summary() -> None:
    board = amortcover_board((
        AmortcoverRow("summer cohort", 6000000, 4500000),
        AmortcoverRow("winter cohort", 2400000, 1500000),
        AmortcoverRow("academy cohort", 900000, 810000),
    ))
    assert [line.amortcover_line_rate_bp
            for line in board.amortcover_lines] == [7500, 6250, 9000]
    assert [line.amortcover_line_verdict
            for line in board.amortcover_lines] == [
        'amortcover_even',
        'amortcover_backloaded',
        'amortcover_even']
    assert board.amortcover_binding == "summer cohort"
    assert board.amortcover_overall_bp == 7322
    assert board.amortcover_total_gap_cents == 2490000
    summary = amortcover_summary(board)
    assert summary.amortcover_summary_verdict == "amortcover_summary_watch"
    assert summary.amortcover_summary_binding == "summer cohort"
    assert summary.amortcover_summary_overall_bp == 7322


def test_amortcover_refusals() -> None:
    board_refusals("amortcover", amortcover_board, AmortcoverRow)
