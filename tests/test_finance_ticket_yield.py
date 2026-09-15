"""Ticket yield against face value by stand board."""

from seasonline.finance_ticket_yield import (
    TicketyieldRow,
    ticketyield_board,
    ticketyield_summary,
)
from tests.factories import board_refusals


def test_ticketyield_rates_binding_and_summary() -> None:
    board = ticketyield_board((
        TicketyieldRow("main stand", 2000000, 1800000),
        TicketyieldRow("away end", 900000, 630000),
        TicketyieldRow("family stand", 1100000, 990000),
    ))
    assert [line.ticketyield_line_rate_bp
            for line in board.ticketyield_lines] == [9000, 7000, 9000]
    assert [line.ticketyield_line_verdict
            for line in board.ticketyield_lines] == [
        'ticketyield_full',
        'ticketyield_discounted',
        'ticketyield_full']
    assert board.ticketyield_binding == "away end"
    assert board.ticketyield_overall_bp == 8550
    assert board.ticketyield_total_gap_cents == 580000
    summary = ticketyield_summary(board)
    assert summary.ticketyield_summary_verdict == "ticketyield_summary_strong"
    assert summary.ticketyield_summary_binding == "away end"
    assert summary.ticketyield_summary_overall_bp == 8550


def test_ticketyield_refusals() -> None:
    board_refusals("ticketyield", ticketyield_board, TicketyieldRow)
