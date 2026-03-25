"""European qualification conversion by era board."""

from seasonline.history_european_qualification import (
    EuroqualRow,
    euroqual_board,
    euroqual_summary,
)
from tests.factories import board_refusals


def test_euroqual_rates_binding_and_summary() -> None:
    board = euroqual_board((
        EuroqualRow("founding era", 40, 14),
        EuroqualRow("expansion era", 60, 30),
        EuroqualRow("modern era", 50, 28),
    ))
    assert [line.euroqual_line_rate_bp
            for line in board.euroqual_lines] == [3500, 5000, 5600]
    assert [line.euroqual_line_verdict
            for line in board.euroqual_lines] == [
        'euroqual_narrow',
        'euroqual_regular',
        'euroqual_regular']
    assert board.euroqual_binding == "expansion era"
    assert board.euroqual_overall_bp == 7000
    assert board.euroqual_total_shortfall == 78
    summary = euroqual_summary(board)
    assert summary.euroqual_summary_verdict == "euroqual_summary_strong"
    assert summary.euroqual_summary_binding == "expansion era"
    assert summary.euroqual_summary_overall_bp == 7000


def test_euroqual_refusals() -> None:
    board_refusals("euroqual", euroqual_board, EuroqualRow)
