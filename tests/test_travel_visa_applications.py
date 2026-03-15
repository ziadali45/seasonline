"""Player visa application completion against plan board."""

from seasonline.travel_visa_applications import (
    VisacaseRow,
    visacase_board,
    visacase_summary,
)
from tests.factories import refusal_batch


def test_visacase_rates_binding_and_summary() -> None:
    board = visacase_board((
        VisacaseRow("first team", 16, 13),
        VisacaseRow("reserve team", 15, 17),
        VisacaseRow("academy team", 14, 14),
    ))
    assert [line.visacase_line_rate_bp
            for line in board.visacase_lines] == [8125, 11333, 10000]
    assert [line.visacase_line_verdict
            for line in board.visacase_lines] == [
        'visacase_refused',
        'visacase_pending',
        'visacase_granted']
    assert board.visacase_binding == "reserve team"
    assert board.visacase_overall_bp == 9777
    assert board.visacase_total_variance == -1
    summary = visacase_summary(board)
    assert summary.visacase_summary_verdict == "visacase_summary_watch"
    assert summary.visacase_summary_binding == "reserve team"
    assert summary.visacase_summary_overall_bp == 9777


def test_visacase_refusals() -> None:
    with refusal_batch("visacase_refusals") as case:
        case("visacase_no_rows", lambda: visacase_board(()))
        case("visacase_count_negative",
             lambda: visacase_board((VisacaseRow("probe", -1, 0),)))
        case("visacase_floor_range",
             lambda: visacase_board((VisacaseRow("probe", 10, 5),),
                                    visacase_floor_bp=10001))
