"""Team coach journey completion against plan board."""

from seasonline.travel_coach_journeys import (
    CoachjourneyRow,
    coachjourney_board,
    coachjourney_summary,
)
from tests.factories import board_refusals


def test_coachjourney_rates_binding_and_summary() -> None:
    board = coachjourney_board((
        CoachjourneyRow("upper tier", 20, 17),
        CoachjourneyRow("lower tier", 20, 22),
        CoachjourneyRow("hospitality tier", 8, 8),
    ))
    assert [line.coachjourney_line_rate_bp
            for line in board.coachjourney_lines] == [8500, 11000, 10000]
    assert [line.coachjourney_line_verdict
            for line in board.coachjourney_lines] == [
        'coachjourney_missed',
        'coachjourney_partial',
        'coachjourney_complete']
    assert board.coachjourney_binding == "lower tier"
    assert board.coachjourney_overall_bp == 9791
    assert board.coachjourney_total_variance == -1
    summary = coachjourney_summary(board)
    assert summary.coachjourney_summary_verdict == "coachjourney_summary_watch"
    assert summary.coachjourney_summary_binding == "lower tier"
    assert summary.coachjourney_summary_overall_bp == 9791


def test_coachjourney_refusals() -> None:
    board_refusals("coachjourney", coachjourney_board, CoachjourneyRow)
