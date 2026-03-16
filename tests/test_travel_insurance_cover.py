"""Travel insurance cover against plan board."""

from seasonline.travel_insurance_cover import (
    TravelcoverRow,
    travelcover_board,
    travelcover_summary,
)
from tests.factories import refusal_batch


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
    with refusal_batch("travelcover_refusals") as case:
        case("travelcover_no_rows", lambda: travelcover_board(()))
        case("travelcover_count_negative",
             lambda: travelcover_board((TravelcoverRow("probe", -1, 0),)))
        case("travelcover_floor_range",
             lambda: travelcover_board((TravelcoverRow("probe", 10, 5),),
                                    travelcover_floor_bp=10001))
