"""Youth travel supervision ratio cover board."""

from seasonline.safeguarding_travel_supervision import (
    TravelsupervisionRow,
    travelsupervision_board,
    travelsupervision_summary,
)
from tests.factories import board_refusals


def test_travelcover_rates_binding_and_summary() -> None:
    board = travelsupervision_board((
        TravelsupervisionRow("away coaches", 40, 38),
        TravelsupervisionRow("tournament trips", 24, 19),
        TravelsupervisionRow("training transport", 60, 57),
    ))
    assert [line.travelsupervision_line_rate_bp
            for line in board.travelsupervision_lines] == [9500, 7916, 9500]
    assert [line.travelsupervision_line_verdict
            for line in board.travelsupervision_lines] == [
        'travelsupervision_supervised',
        'travelsupervision_thin',
        'travelsupervision_supervised']
    assert board.travelsupervision_binding == "away coaches"
    assert board.travelsupervision_overall_bp == 9193
    assert board.travelsupervision_total_spare == 10
    summary = travelsupervision_summary(board)
    assert summary.travelsupervision_summary_verdict == "travelsupervision_summary_strong"
    assert summary.travelsupervision_summary_binding == "away coaches"
    assert summary.travelsupervision_summary_overall_bp == 9193


def test_travelcover_refusals() -> None:
    board_refusals("travelsupervision", travelsupervision_board, TravelsupervisionRow)
