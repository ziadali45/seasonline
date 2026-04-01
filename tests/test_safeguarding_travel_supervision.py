"""Youth travel supervision ratio cover board."""

from seasonline.safeguarding_travel_supervision import (
    TravelcoverRow,
    travelcover_board,
    travelcover_summary,
)
from tests.factories import board_refusals


def test_travelcover_rates_binding_and_summary() -> None:
    board = travelcover_board((
        TravelcoverRow("away coaches", 40, 38),
        TravelcoverRow("tournament trips", 24, 19),
        TravelcoverRow("training transport", 60, 57),
    ))
    assert [line.travelcover_line_rate_bp
            for line in board.travelcover_lines] == [9500, 7916, 9500]
    assert [line.travelcover_line_verdict
            for line in board.travelcover_lines] == [
        'travelcover_supervised',
        'travelcover_thin',
        'travelcover_supervised']
    assert board.travelcover_binding == "away coaches"
    assert board.travelcover_overall_bp == 9193
    assert board.travelcover_total_spare == 10
    summary = travelcover_summary(board)
    assert summary.travelcover_summary_verdict == "travelcover_summary_strong"
    assert summary.travelcover_summary_binding == "away coaches"
    assert summary.travelcover_summary_overall_bp == 9193


def test_travelcover_refusals() -> None:
    board_refusals("travelcover", travelcover_board, TravelcoverRow)
