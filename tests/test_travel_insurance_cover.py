"""Travel insurance cover against plan board."""

from seasonline.travel_insurance_cover import (
    TravelcoverRow,
    travelcover_board,
    travelcover_summary,
)
from tests.factories import board_refusals


def test_travelcover_rates_binding_and_summary() -> None:
    board = travelcover_board((
        TravelcoverRow("matchday one", 23, 20),
        TravelcoverRow("matchday two", 20, 22),
        TravelcoverRow("matchday three", 17, 17),
    ))
    assert [line.travelcover_line_rate_bp
            for line in board.travelcover_lines] == [8695, 11000, 10000]
    assert [line.travelcover_line_verdict
            for line in board.travelcover_lines] == [
        'travelcover_lapsed',
        'travelcover_partial',
        'travelcover_active']
    assert board.travelcover_binding == "matchday two"
    assert board.travelcover_overall_bp == 9833
    assert board.travelcover_total_variance == -1
    summary = travelcover_summary(board)
    assert summary.travelcover_summary_verdict == "travelcover_summary_watch"
    assert summary.travelcover_summary_binding == "matchday two"
    assert summary.travelcover_summary_overall_bp == 9833


def test_travelcover_refusals() -> None:
    board_refusals("travelcover", travelcover_board, TravelcoverRow)
