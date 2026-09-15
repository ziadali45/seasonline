"""Cash reserve against monthly obligations board."""

from seasonline.finance_cash_reserve import (
    ReservecoverRow,
    reservecover_board,
    reservecover_summary,
)
from tests.factories import board_refusals


def test_reservecover_rates_binding_and_summary() -> None:
    board = reservecover_board((
        ReservecoverRow("payroll", 2500000, 2500000),
        ReservecoverRow("venue costs", 700000, 560000),
        ReservecoverRow("travel", 400000, 280000),
    ))
    assert [line.reservecover_line_rate_bp
            for line in board.reservecover_lines] == [10000, 8000, 7000]
    assert [line.reservecover_line_verdict
            for line in board.reservecover_lines] == [
        'reservecover_buffered',
        'reservecover_thin',
        'reservecover_thin']
    assert board.reservecover_binding == "venue costs"
    assert board.reservecover_overall_bp == 9277
    assert board.reservecover_total_gap_cents == 260000
    summary = reservecover_summary(board)
    assert summary.reservecover_summary_verdict == "reservecover_summary_strong"
    assert summary.reservecover_summary_binding == "venue costs"
    assert summary.reservecover_summary_overall_bp == 9277


def test_reservecover_refusals() -> None:
    board_refusals("reservecover", reservecover_board, ReservecoverRow)
