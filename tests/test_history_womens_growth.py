"""Womens competition growth by era board."""

from seasonline.history_womens_growth import (
    WomensgrowthRow,
    womensgrowth_board,
    womensgrowth_summary,
)
from tests.factories import board_refusals


def test_womensgrowth_rates_binding_and_summary() -> None:
    board = womensgrowth_board((
        WomensgrowthRow("founding era", 20, 6),
        WomensgrowthRow("expansion era", 40, 24),
        WomensgrowthRow("modern era", 60, 42),
    ))
    assert [line.womensgrowth_line_rate_bp
            for line in board.womensgrowth_lines] == [3000, 6000, 7000]
    assert [line.womensgrowth_line_verdict
            for line in board.womensgrowth_lines] == [
        'womensgrowth_emerging',
        'womensgrowth_established',
        'womensgrowth_established']
    assert board.womensgrowth_binding == "modern era"
    assert board.womensgrowth_overall_bp == 21000
    assert board.womensgrowth_total_shortfall == 48
    summary = womensgrowth_summary(board)
    assert summary.womensgrowth_summary_verdict == "womensgrowth_summary_strong"
    assert summary.womensgrowth_summary_binding == "modern era"
    assert summary.womensgrowth_summary_overall_bp == 21000


def test_womensgrowth_refusals() -> None:
    board_refusals("womensgrowth", womensgrowth_board, WomensgrowthRow)
