"""First aid point cover against plan board."""

from seasonline.matchday_first_aid_points import (
    FirstaidpointRow,
    firstaidpoint_board,
    firstaidpoint_summary,
)
from tests.factories import board_refusals


def test_firstaidpoint_rates_binding_and_summary() -> None:
    board = firstaidpoint_board((
        FirstaidpointRow("gate a", 15, 12),
        FirstaidpointRow("gate b", 10, 12),
        FirstaidpointRow("gate c", 17, 17),
    ))
    assert [line.firstaidpoint_line_rate_bp
            for line in board.firstaidpoint_lines] == [8000, 12000, 10000]
    assert [line.firstaidpoint_line_verdict
            for line in board.firstaidpoint_lines] == [
        'firstaidpoint_dark',
        'firstaidpoint_thin',
        'firstaidpoint_ready']
    assert board.firstaidpoint_binding == "gate b"
    assert board.firstaidpoint_overall_bp == 9761
    assert board.firstaidpoint_total_variance == -1
    summary = firstaidpoint_summary(board)
    assert summary.firstaidpoint_summary_verdict == "firstaidpoint_summary_watch"
    assert summary.firstaidpoint_summary_binding == "gate b"
    assert summary.firstaidpoint_summary_overall_bp == 9761


def test_firstaidpoint_refusals() -> None:
    board_refusals("firstaidpoint", firstaidpoint_board, FirstaidpointRow)
