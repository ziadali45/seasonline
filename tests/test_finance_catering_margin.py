"""Catering margin against sales by outlet board."""

from seasonline.finance_catering_margin import (
    CateringmarginRow,
    cateringmargin_board,
    cateringmargin_summary,
)
from tests.factories import refusal_batch


def test_cateringmargin_rates_binding_and_summary() -> None:
    board = cateringmargin_board((
        CateringmarginRow("concourse kiosks", 1200000, 720000),
        CateringmarginRow("hospitality suites", 2000000, 1400000),
        CateringmarginRow("away end", 500000, 250000),
    ))
    assert [line.cateringmargin_line_rate_bp
            for line in board.cateringmargin_lines] == [6000, 7000, 5000]
    assert [line.cateringmargin_line_verdict
            for line in board.cateringmargin_lines] == [
        'cateringmargin_healthy',
        'cateringmargin_healthy',
        'cateringmargin_thin']
    assert board.cateringmargin_binding == "hospitality suites"
    assert board.cateringmargin_overall_bp == 6405
    assert board.cateringmargin_total_gap_cents == 1330000
    summary = cateringmargin_summary(board)
    assert summary.cateringmargin_summary_verdict == "cateringmargin_summary_strong"
    assert summary.cateringmargin_summary_binding == "hospitality suites"
    assert summary.cateringmargin_summary_overall_bp == 6405


def test_cateringmargin_refusals() -> None:
    with refusal_batch("cateringmargin_refusals") as case:
        case("cateringmargin_no_rows", lambda: cateringmargin_board(()))
        case("cateringmargin_count_negative",
             lambda: cateringmargin_board((CateringmarginRow("probe", -1, 0),)))
        case("cateringmargin_floor_range",
             lambda: cateringmargin_board((CateringmarginRow("probe", 10, 5),),
                                    cateringmargin_floor_bp=10001))
