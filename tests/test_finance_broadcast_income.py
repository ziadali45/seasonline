"""Broadcast income against forecast board."""

from seasonline.finance_broadcast_income import (
    BroadcastyieldRow,
    broadcastyield_board,
    broadcastyield_summary,
)
from tests.factories import refusal_batch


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
    with refusal_batch("broadcastyield_refusals") as case:
        case("broadcastyield_no_rows", lambda: broadcastyield_board(()))
        case("broadcastyield_count_negative",
             lambda: broadcastyield_board((BroadcastyieldRow("probe", -1, 0),)))
        case("broadcastyield_floor_range",
             lambda: broadcastyield_board((BroadcastyieldRow("probe", 10, 5),),
                                    broadcastyield_floor_bp=10001))
