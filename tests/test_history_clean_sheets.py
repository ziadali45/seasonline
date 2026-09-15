"""Clean sheet rate by defensive era board."""

from seasonline.history_clean_sheets import (
    SheetrateRow,
    sheetrate_board,
    sheetrate_summary,
)
from tests.factories import board_refusals


def test_sheetrate_rates_binding_and_summary() -> None:
    board = sheetrate_board((
        SheetrateRow("founding era", 200, 50),
        SheetrateRow("defensive era", 200, 80),
        SheetrateRow("modern era", 200, 66),
    ))
    assert [line.sheetrate_line_rate_bp
            for line in board.sheetrate_lines] == [2500, 4000, 3300]
    assert [line.sheetrate_line_verdict
            for line in board.sheetrate_lines] == [
        'sheetrate_open',
        'sheetrate_solid',
        'sheetrate_solid']
    assert board.sheetrate_binding == "founding era"
    assert board.sheetrate_overall_bp == 3266
    assert board.sheetrate_total_failed == 404
    summary = sheetrate_summary(board)
    assert summary.sheetrate_summary_verdict == "sheetrate_summary_strong"
    assert summary.sheetrate_summary_binding == "founding era"
    assert summary.sheetrate_summary_overall_bp == 3266


def test_sheetrate_refusals() -> None:
    board_refusals("sheetrate", sheetrate_board, SheetrateRow)
