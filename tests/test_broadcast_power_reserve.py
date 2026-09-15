"""Broadcast power reserve against load board."""

from seasonline.broadcast_power_reserve import (
    PowercoverRow,
    powercover_board,
    powercover_summary,
)
from tests.factories import board_refusals


def test_powercover_rates_binding_and_summary() -> None:
    board = powercover_board((
        PowercoverRow("truck power", 400000, 360000),
        PowercoverRow("gantry power", 150000, 120000),
        PowercoverRow("studio power", 250000, 240000),
    ))
    assert [line.powercover_line_rate_bp
            for line in board.powercover_lines] == [9000, 8000, 9600]
    assert [line.powercover_line_verdict
            for line in board.powercover_lines] == [
        'powercover_reserved',
        'powercover_tight',
        'powercover_reserved']
    assert board.powercover_binding == "truck power"
    assert board.powercover_overall_bp == 9000
    assert board.powercover_total_gap_cents == 80000
    summary = powercover_summary(board)
    assert summary.powercover_summary_verdict == "powercover_summary_strong"
    assert summary.powercover_summary_binding == "truck power"
    assert summary.powercover_summary_overall_bp == 9000


def test_powercover_refusals() -> None:
    board_refusals("powercover", powercover_board, PowercoverRow)
