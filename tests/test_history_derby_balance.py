"""Derby result balance across fixtures board."""

from seasonline.history_derby_balance import (
    DerbybalanceRow,
    derbybalance_board,
    derbybalance_summary,
)
from tests.factories import refusal_batch


def test_derbybalance_rates_binding_and_summary() -> None:
    board = derbybalance_board((
        DerbybalanceRow("city derby", 100, 45),
        DerbybalanceRow("county derby", 80, 28),
        DerbybalanceRow("coastal derby", 60, 30),
    ))
    assert [line.derbybalance_line_rate_bp
            for line in board.derbybalance_lines] == [4500, 3500, 5000]
    assert [line.derbybalance_line_verdict
            for line in board.derbybalance_lines] == [
        'derbybalance_even',
        'derbybalance_one_sided',
        'derbybalance_even']
    assert board.derbybalance_binding == "city derby"
    assert board.derbybalance_overall_bp == 4291
    assert board.derbybalance_total_failed == 137
    summary = derbybalance_summary(board)
    assert summary.derbybalance_summary_verdict == "derbybalance_summary_strong"
    assert summary.derbybalance_summary_binding == "city derby"
    assert summary.derbybalance_summary_overall_bp == 4291


def test_derbybalance_refusals() -> None:
    with refusal_batch("derbybalance_refusals") as case:
        case("derbybalance_no_rows", lambda: derbybalance_board(()))
        case("derbybalance_count_negative",
             lambda: derbybalance_board((DerbybalanceRow("probe", -1, 0),)))
        case("derbybalance_floor_range",
             lambda: derbybalance_board((DerbybalanceRow("probe", 10, 5),),
                                    derbybalance_floor_bp=10001))
