"""Finals volunteer shift fill by team board."""

from seasonline.finals_volunteer_shifts import (
    VolunteerfillRow,
    volunteerfill_board,
    volunteerfill_summary,
)
from tests.factories import board_refusals


def test_volunteerfill_rates_binding_and_summary() -> None:
    board = volunteerfill_board((
        VolunteerfillRow("welcome team", 120, 114),
        VolunteerfillRow("accreditation team", 80, 64),
        VolunteerfillRow("transport team", 60, 58),
    ))
    assert [line.volunteerfill_line_rate_bp
            for line in board.volunteerfill_lines] == [9500, 8000, 9666]
    assert [line.volunteerfill_line_verdict
            for line in board.volunteerfill_lines] == [
        'volunteerfill_covered',
        'volunteerfill_thin',
        'volunteerfill_covered']
    assert board.volunteerfill_binding == "transport team"
    assert board.volunteerfill_overall_bp == 9076
    assert board.volunteerfill_total_spare == 24
    summary = volunteerfill_summary(board)
    assert summary.volunteerfill_summary_verdict == "volunteerfill_summary_strong"
    assert summary.volunteerfill_summary_binding == "transport team"
    assert summary.volunteerfill_summary_overall_bp == 9076


def test_volunteerfill_refusals() -> None:
    board_refusals("volunteerfill", volunteerfill_board, VolunteerfillRow)
