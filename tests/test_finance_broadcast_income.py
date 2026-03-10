"""Broadcast income against forecast board."""

from seasonline.finance_broadcast_income import (
    BroadcastyieldRow,
    broadcastyield_board,
    broadcastyield_summary,
)
from tests.factories import board_refusals


def test_broadcastyield_rates_binding_and_summary() -> None:
    board = broadcastyield_board((
        BroadcastyieldRow("domestic rights", 8000000, 7600000),
        BroadcastyieldRow("international rights", 4000000, 3200000),
        BroadcastyieldRow("highlights", 1000000, 950000),
    ))
    assert [line.broadcastyield_line_rate_bp
            for line in board.broadcastyield_lines] == [9500, 8000, 9500]
    assert [line.broadcastyield_line_verdict
            for line in board.broadcastyield_lines] == [
        'broadcastyield_delivering',
        'broadcastyield_soft',
        'broadcastyield_delivering']
    assert board.broadcastyield_binding == "international rights"
    assert board.broadcastyield_overall_bp == 9038
    assert board.broadcastyield_total_gap_cents == 1250000
    summary = broadcastyield_summary(board)
    assert summary.broadcastyield_summary_verdict == "broadcastyield_summary_strong"
    assert summary.broadcastyield_summary_binding == "international rights"
    assert summary.broadcastyield_summary_overall_bp == 9038


def test_broadcastyield_refusals() -> None:
    board_refusals("broadcastyield", broadcastyield_board, BroadcastyieldRow)
