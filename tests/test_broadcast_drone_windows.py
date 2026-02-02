"""Drone window usage against clearance board."""

from seasonline.broadcast_drone_windows import (
    DroneclockRow,
    droneclock_board,
    droneclock_summary,
)
from tests.factories import refusal_batch


def test_droneclock_rates_binding_and_summary() -> None:
    board = droneclock_board((
        DroneclockRow("arrival shots", 15, 12),
        DroneclockRow("stadium orbit", 20, 24),
        DroneclockRow("departure shots", 10, 10),
    ))
    assert [line.droneclock_line_rate_bp
            for line in board.droneclock_lines] == [8000, 12000, 10000]
    assert [line.droneclock_line_verdict
            for line in board.droneclock_lines] == [
        'droneclock_grounded',
        'droneclock_overrun',
        'droneclock_cleared']
    assert board.droneclock_binding == "stadium orbit"
    assert board.droneclock_overall_bp == 10222
    assert board.droneclock_total_variance == 1
    summary = droneclock_summary(board)
    assert summary.droneclock_summary_verdict == "droneclock_summary_strong"
    assert summary.droneclock_summary_binding == "stadium orbit"
    assert summary.droneclock_summary_overall_bp == 10222


def test_droneclock_refusals() -> None:
    with refusal_batch("droneclock_refusals") as case:
        case("droneclock_no_rows", lambda: droneclock_board(()))
        case("droneclock_count_negative",
             lambda: droneclock_board((DroneclockRow("probe", -1, 0),)))
        case("droneclock_floor_range",
             lambda: droneclock_board((DroneclockRow("probe", 10, 5),),
                                    droneclock_floor_bp=10001))
