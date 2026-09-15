"""Accessible entrance openings against plan board."""

from seasonline.matchday_accessible_entrances import (
    AccessgateRow,
    accessgate_board,
    accessgate_summary,
)
from tests.factories import board_refusals


def test_accessgate_rates_binding_and_summary() -> None:
    board = accessgate_board((
        AccessgateRow("first team", 22, 19),
        AccessgateRow("reserve team", 15, 17),
        AccessgateRow("academy team", 8, 8),
    ))
    assert [line.accessgate_line_rate_bp
            for line in board.accessgate_lines] == [8636, 11333, 10000]
    assert [line.accessgate_line_verdict
            for line in board.accessgate_lines] == [
        'accessgate_shut',
        'accessgate_short',
        'accessgate_open']
    assert board.accessgate_binding == "reserve team"
    assert board.accessgate_overall_bp == 9777
    assert board.accessgate_total_variance == -1
    summary = accessgate_summary(board)
    assert summary.accessgate_summary_verdict == "accessgate_summary_watch"
    assert summary.accessgate_summary_binding == "reserve team"
    assert summary.accessgate_summary_overall_bp == 9777


def test_accessgate_refusals() -> None:
    board_refusals("accessgate", accessgate_board, AccessgateRow)
