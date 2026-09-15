"""Historical transfer spend against budget board."""

from seasonline.history_transfer_spend import (
    SpendcoverRow,
    spendcover_board,
    spendcover_summary,
)
from tests.factories import board_refusals


def test_spendcover_rates_binding_and_summary() -> None:
    board = spendcover_board((
        SpendcoverRow("founding era", 500000, 300000),
        SpendcoverRow("expansion era", 2000000, 1900000),
        SpendcoverRow("modern era", 9000000, 7200000),
    ))
    assert [line.spendcover_line_rate_bp
            for line in board.spendcover_lines] == [6000, 9500, 8000]
    assert [line.spendcover_line_verdict
            for line in board.spendcover_lines] == [
        'spendcover_cautious',
        'spendcover_committed',
        'spendcover_cautious']
    assert board.spendcover_binding == "modern era"
    assert board.spendcover_overall_bp == 8173
    assert board.spendcover_total_gap_cents == 2100000
    summary = spendcover_summary(board)
    assert summary.spendcover_summary_verdict == "spendcover_summary_watch"
    assert summary.spendcover_summary_binding == "modern era"
    assert summary.spendcover_summary_overall_bp == 8173


def test_spendcover_refusals() -> None:
    board_refusals("spendcover", spendcover_board, SpendcoverRow)
