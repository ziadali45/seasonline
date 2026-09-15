"""Archive rights clearance by era board."""

from seasonline.broadcast_archive_rights import (
    RightscoverRow,
    rightscover_board,
    rightscover_summary,
)
from tests.factories import board_refusals


def test_rightscover_rates_binding_and_summary() -> None:
    board = rightscover_board((
        RightscoverRow("recent seasons", 400, 388),
        RightscoverRow("expansion seasons", 600, 480),
        RightscoverRow("founding seasons", 300, 225),
    ))
    assert [line.rightscover_line_rate_bp
            for line in board.rightscover_lines] == [9700, 8000, 7500]
    assert [line.rightscover_line_verdict
            for line in board.rightscover_lines] == [
        'rightscover_cleared',
        'rightscover_partial',
        'rightscover_partial']
    assert board.rightscover_binding == "expansion seasons"
    assert board.rightscover_overall_bp == 5625
    assert board.rightscover_total_shortfall == 207
    summary = rightscover_summary(board)
    assert summary.rightscover_summary_verdict == "rightscover_summary_watch"
    assert summary.rightscover_summary_binding == "expansion seasons"
    assert summary.rightscover_summary_overall_bp == 5625


def test_rightscover_refusals() -> None:
    board_refusals("rightscover", rightscover_board, RightscoverRow)
