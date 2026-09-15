"""Finals catering stock cover by outlet board."""

from seasonline.finals_catering_stock import (
    CaterstockRow,
    caterstock_board,
    caterstock_summary,
)
from tests.factories import board_refusals


def test_caterstock_rates_binding_and_summary() -> None:
    board = caterstock_board((
        CaterstockRow("concourse kiosks", 900000, 810000),
        CaterstockRow("hospitality suites", 1200000, 960000),
        CaterstockRow("fan zone", 600000, 570000),
    ))
    assert [line.caterstock_line_rate_bp
            for line in board.caterstock_lines] == [9000, 8000, 9500]
    assert [line.caterstock_line_verdict
            for line in board.caterstock_lines] == [
        'caterstock_stocked',
        'caterstock_short',
        'caterstock_stocked']
    assert board.caterstock_binding == "hospitality suites"
    assert board.caterstock_overall_bp == 8666
    assert board.caterstock_total_gap_cents == 360000
    summary = caterstock_summary(board)
    assert summary.caterstock_summary_verdict == "caterstock_summary_watch"
    assert summary.caterstock_summary_binding == "hospitality suites"
    assert summary.caterstock_summary_overall_bp == 8666


def test_caterstock_refusals() -> None:
    board_refusals("caterstock", caterstock_board, CaterstockRow)
