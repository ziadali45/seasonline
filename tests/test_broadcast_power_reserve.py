"""Broadcast power reserve against load board."""

from seasonline.broadcast_power_reserve import (
    PowercoverRow,
    powercover_board,
    powercover_summary,
)
from tests.factories import refusal_batch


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
    with refusal_batch("powercover_refusals") as case:
        case("powercover_no_rows", lambda: powercover_board(()))
        case("powercover_count_negative",
             lambda: powercover_board((PowercoverRow("probe", -1, 0),)))
        case("powercover_floor_range",
             lambda: powercover_board((PowercoverRow("probe", 10, 5),),
                                    powercover_floor_bp=10001))
