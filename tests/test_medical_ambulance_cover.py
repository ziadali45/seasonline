"""Ambulance cover hours against plan board."""

from seasonline.medical_ambulance_cover import (
    AmbulancecoverRow,
    ambulancecover_board,
    ambulancecover_summary,
)
from tests.factories import refusal_batch


def test_ambulancecover_rates_binding_and_summary() -> None:
    board = ambulancecover_board((
        AmbulancecoverRow("north stand", 18, 15),
        AmbulancecoverRow("east stand", 10, 12),
        AmbulancecoverRow("south stand", 8, 8),
    ))
    assert [line.ambulancecover_line_rate_bp
            for line in board.ambulancecover_lines] == [8333, 12000, 10000]
    assert [line.ambulancecover_line_verdict
            for line in board.ambulancecover_lines] == [
        'ambulancecover_absent',
        'ambulancecover_thin',
        'ambulancecover_ready']
    assert board.ambulancecover_binding == "east stand"
    assert board.ambulancecover_overall_bp == 9722
    assert board.ambulancecover_total_variance == -1
    summary = ambulancecover_summary(board)
    assert summary.ambulancecover_summary_verdict == "ambulancecover_summary_watch"
    assert summary.ambulancecover_summary_binding == "east stand"
    assert summary.ambulancecover_summary_overall_bp == 9722


def test_ambulancecover_refusals() -> None:
    with refusal_batch("ambulancecover_refusals") as case:
        case("ambulancecover_no_rows", lambda: ambulancecover_board(()))
        case("ambulancecover_count_negative",
             lambda: ambulancecover_board((AmbulancecoverRow("probe", -1, 0),)))
        case("ambulancecover_floor_range",
             lambda: ambulancecover_board((AmbulancecoverRow("probe", 10, 5),),
                                    ambulancecover_floor_bp=10001))
