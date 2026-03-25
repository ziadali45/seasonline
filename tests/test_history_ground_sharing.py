"""Ground sharing seasons completed by club board."""

from seasonline.history_ground_sharing import (
    SharehistoryRow,
    sharehistory_board,
    sharehistory_summary,
)
from tests.factories import board_refusals


def test_sharehistory_rates_binding_and_summary() -> None:
    board = sharehistory_board((
        SharehistoryRow("city clubs", 20, 18),
        SharehistoryRow("county clubs", 15, 11),
        SharehistoryRow("coastal clubs", 10, 9),
    ))
    assert [line.sharehistory_line_rate_bp
            for line in board.sharehistory_lines] == [9000, 7333, 9000]
    assert [line.sharehistory_line_verdict
            for line in board.sharehistory_lines] == [
        'sharehistory_stable',
        'sharehistory_fragile',
        'sharehistory_stable']
    assert board.sharehistory_binding == "county clubs"
    assert board.sharehistory_overall_bp == 4500
    assert board.sharehistory_total_shortfall == 7
    summary = sharehistory_summary(board)
    assert summary.sharehistory_summary_verdict == "sharehistory_summary_watch"
    assert summary.sharehistory_summary_binding == "county clubs"
    assert summary.sharehistory_summary_overall_bp == 4500


def test_sharehistory_refusals() -> None:
    board_refusals("sharehistory", sharehistory_board, SharehistoryRow)
