"""Historical attendance against capacity board."""

from seasonline.history_attendance_growth import (
    GatehistoryRow,
    gatehistory_board,
    gatehistory_summary,
)
from tests.factories import refusal_batch


def test_gatehistory_rates_binding_and_summary() -> None:
    board = gatehistory_board((
        GatehistoryRow("founding grounds", 10000, 6000),
        GatehistoryRow("post war grounds", 20000, 17000),
        GatehistoryRow("modern grounds", 30000, 27000),
    ))
    assert [line.gatehistory_line_rate_bp
            for line in board.gatehistory_lines] == [6000, 8500, 9000]
    assert [line.gatehistory_line_verdict
            for line in board.gatehistory_lines] == [
        'gatehistory_thin',
        'gatehistory_strong',
        'gatehistory_strong']
    assert board.gatehistory_binding == "modern grounds"
    assert board.gatehistory_overall_bp == 8333
    assert board.gatehistory_total_spare == 10000
    summary = gatehistory_summary(board)
    assert summary.gatehistory_summary_verdict == "gatehistory_summary_strong"
    assert summary.gatehistory_summary_binding == "modern grounds"
    assert summary.gatehistory_summary_overall_bp == 8333


def test_gatehistory_refusals() -> None:
    with refusal_batch("gatehistory_refusals") as case:
        case("gatehistory_no_rows", lambda: gatehistory_board(()))
        case("gatehistory_count_negative",
             lambda: gatehistory_board((GatehistoryRow("probe", -1, 0),)))
        case("gatehistory_floor_range",
             lambda: gatehistory_board((GatehistoryRow("probe", 10, 5),),
                                    gatehistory_floor_bp=10001))
