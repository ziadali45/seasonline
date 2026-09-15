"""Psychology support cover by squad board."""

from seasonline.safeguarding_psychology_cover import (
    PsychcoverRow,
    psychcover_board,
    psychcover_summary,
)
from tests.factories import board_refusals


def test_psychcover_rates_binding_and_summary() -> None:
    board = psychcover_board((
        PsychcoverRow("under sixteen", 60, 54),
        PsychcoverRow("under eighteen", 55, 44),
        PsychcoverRow("senior squad", 30, 29),
    ))
    assert [line.psychcover_line_rate_bp
            for line in board.psychcover_lines] == [9000, 8000, 9666]
    assert [line.psychcover_line_verdict
            for line in board.psychcover_lines] == [
        'psychcover_supported',
        'psychcover_thin',
        'psychcover_supported']
    assert board.psychcover_binding == "senior squad"
    assert board.psychcover_overall_bp == 8758
    assert board.psychcover_total_spare == 18
    summary = psychcover_summary(board)
    assert summary.psychcover_summary_verdict == "psychcover_summary_watch"
    assert summary.psychcover_summary_binding == "senior squad"
    assert summary.psychcover_summary_overall_bp == 8758


def test_psychcover_refusals() -> None:
    board_refusals("psychcover", psychcover_board, PsychcoverRow)
