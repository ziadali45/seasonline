"""Concourse kiosk staffing against plan board."""

from seasonline.matchday_concourse_kiosks import (
    KioskcoverRow,
    kioskcover_board,
    kioskcover_summary,
)
from tests.factories import refusal_batch


def test_kioskcover_rates_binding_and_summary() -> None:
    board = kioskcover_board((
        KioskcoverRow("home end", 19, 16),
        KioskcoverRow("away end", 15, 17),
        KioskcoverRow("main stand", 11, 11),
    ))
    assert [line.kioskcover_line_rate_bp
            for line in board.kioskcover_lines] == [8421, 11333, 10000]
    assert [line.kioskcover_line_verdict
            for line in board.kioskcover_lines] == [
        'kioskcover_dark',
        'kioskcover_thin',
        'kioskcover_ready']
    assert board.kioskcover_binding == "away end"
    assert board.kioskcover_overall_bp == 9777
    assert board.kioskcover_total_variance == -1
    summary = kioskcover_summary(board)
    assert summary.kioskcover_summary_verdict == "kioskcover_summary_watch"
    assert summary.kioskcover_summary_binding == "away end"
    assert summary.kioskcover_summary_overall_bp == 9777


def test_kioskcover_refusals() -> None:
    with refusal_batch("kioskcover_refusals") as case:
        case("kioskcover_no_rows", lambda: kioskcover_board(()))
        case("kioskcover_count_negative",
             lambda: kioskcover_board((KioskcoverRow("probe", -1, 0),)))
        case("kioskcover_floor_range",
             lambda: kioskcover_board((KioskcoverRow("probe", 10, 5),),
                                    kioskcover_floor_bp=10001))
