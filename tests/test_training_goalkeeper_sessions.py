"""Goalkeeper session delivery against plan board."""

from seasonline.training_goalkeeper_sessions import (
    KeepersessionRow,
    keepersession_board,
    keepersession_summary,
)
from tests.factories import board_refusals


def test_keepersession_rates_binding_and_summary() -> None:
    board = keepersession_board((
        KeepersessionRow("first team", 22, 19),
        KeepersessionRow("reserve team", 15, 17),
        KeepersessionRow("academy team", 8, 8),
    ))
    assert [line.keepersession_line_rate_bp
            for line in board.keepersession_lines] == [8636, 11333, 10000]
    assert [line.keepersession_line_verdict
            for line in board.keepersession_lines] == [
        'keepersession_missed',
        'keepersession_partial',
        'keepersession_delivered']
    assert board.keepersession_binding == "reserve team"
    assert board.keepersession_overall_bp == 9777
    assert board.keepersession_total_variance == -1
    summary = keepersession_summary(board)
    assert summary.keepersession_summary_verdict == "keepersession_summary_watch"
    assert summary.keepersession_summary_binding == "reserve team"
    assert summary.keepersession_summary_overall_bp == 9777


def test_keepersession_refusals() -> None:
    board_refusals("keepersession", keepersession_board, KeepersessionRow)
