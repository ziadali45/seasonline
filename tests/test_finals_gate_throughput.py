"""Finals gate throughput by entrance board."""

from seasonline.finals_gate_throughput import GateflowRow, gateflow_board, gateflow_summary
from tests.factories import refusal_batch


def test_gateflow_rates_binding_and_summary() -> None:
    board = gateflow_board((
        GateflowRow("north gate", 4000, 3600),
        GateflowRow("south gate", 3000, 2100),
        GateflowRow("east gate", 2000, 1900),
    ))
    assert [line.gateflow_line_rate_bp for line in board.gateflow_lines] == [9000, 7000, 9500]
    assert [line.gateflow_line_verdict
            for line in board.gateflow_lines] == [
        'gateflow_flowing',
        'gateflow_tight',
        'gateflow_flowing']
    assert board.gateflow_binding == "east gate"
    assert board.gateflow_overall_bp == 8444
    assert board.gateflow_total_spare == 1400
    summary = gateflow_summary(board)
    assert summary.gateflow_summary_verdict == "gateflow_summary_watch"
    assert summary.gateflow_summary_binding == "east gate"
    assert summary.gateflow_summary_overall_bp == 8444
    assert gateflow_summary(
        board, gateflow_floor_bp=8000).gateflow_summary_verdict == (
        "gateflow_summary_strong")
    assert gateflow_summary(
        board, gateflow_floor_bp=9000).gateflow_summary_verdict == (
        "gateflow_summary_watch")


def test_gateflow_refusals() -> None:
    with refusal_batch("gateflow_refusals") as case:
        case("gateflow_no_rows", lambda: gateflow_board(()))
        case("gateflow_count_negative",
             lambda: gateflow_board((GateflowRow("probe", -1, 0),)))
        case("gateflow_floor_range",
             lambda: gateflow_board((GateflowRow("probe", 10, 5),),
                                    gateflow_floor_bp=10001))
