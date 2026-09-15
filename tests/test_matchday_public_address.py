"""Public address zone cover against plan board."""

from seasonline.matchday_public_address import (
    PacoverRow,
    pacover_board,
    pacover_summary,
)
from tests.factories import board_refusals


def test_pacover_rates_binding_and_summary() -> None:
    board = pacover_board((
        PacoverRow("north stand", 24, 21),
        PacoverRow("east stand", 10, 12),
        PacoverRow("south stand", 8, 8),
    ))
    assert [line.pacover_line_rate_bp
            for line in board.pacover_lines] == [8750, 12000, 10000]
    assert [line.pacover_line_verdict
            for line in board.pacover_lines] == [
        'pacover_silent',
        'pacover_thin',
        'pacover_live']
    assert board.pacover_binding == "east stand"
    assert board.pacover_overall_bp == 9761
    assert board.pacover_total_variance == -1
    summary = pacover_summary(board)
    assert summary.pacover_summary_verdict == "pacover_summary_watch"
    assert summary.pacover_summary_binding == "east stand"
    assert summary.pacover_summary_overall_bp == 9761


def test_pacover_refusals() -> None:
    board_refusals("pacover", pacover_board, PacoverRow)
