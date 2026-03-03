"""Finals supporter coach loading by route board."""

from seasonline.finals_transport_load import CoachloadRow, coachload_board, coachload_summary
from tests.factories import board_refusals


def test_coachload_rates_binding_and_summary() -> None:
    board = coachload_board((
        CoachloadRow("city centre", 50, 46),
        CoachloadRow("airport", 30, 18),
        CoachloadRow("rail station", 40, 38),
    ))
    assert [line.coachload_line_rate_bp for line in board.coachload_lines] == [9200, 6000, 9500]
    assert [line.coachload_line_verdict
            for line in board.coachload_lines] == [
        'coachload_full',
        'coachload_light',
        'coachload_full']
    assert board.coachload_binding == "rail station"
    assert board.coachload_overall_bp == 8500
    assert board.coachload_total_spare == 18
    summary = coachload_summary(board)
    assert summary.coachload_summary_verdict == "coachload_summary_strong"
    assert summary.coachload_summary_binding == "rail station"
    assert summary.coachload_summary_overall_bp == 8500


def test_coachload_refusals() -> None:
    board_refusals("coachload", coachload_board, CoachloadRow)
