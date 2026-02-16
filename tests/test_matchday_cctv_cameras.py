"""CCTV camera availability against plan board."""

from seasonline.matchday_cctv_cameras import (
    CctvcoverRow,
    cctvcover_board,
    cctvcover_summary,
)
from tests.factories import refusal_batch


def test_cctvcover_rates_binding_and_summary() -> None:
    board = cctvcover_board((
        CctvcoverRow("matchday one", 17, 14),
        CctvcoverRow("matchday two", 20, 22),
        CctvcoverRow("matchday three", 17, 17),
    ))
    assert [line.cctvcover_line_rate_bp
            for line in board.cctvcover_lines] == [8235, 11000, 10000]
    assert [line.cctvcover_line_verdict
            for line in board.cctvcover_lines] == [
        'cctvcover_dark',
        'cctvcover_thin',
        'cctvcover_live']
    assert board.cctvcover_binding == "matchday two"
    assert board.cctvcover_overall_bp == 9814
    assert board.cctvcover_total_variance == -1
    summary = cctvcover_summary(board)
    assert summary.cctvcover_summary_verdict == "cctvcover_summary_watch"
    assert summary.cctvcover_summary_binding == "matchday two"
    assert summary.cctvcover_summary_overall_bp == 9814


def test_cctvcover_refusals() -> None:
    with refusal_batch("cctvcover_refusals") as case:
        case("cctvcover_no_rows", lambda: cctvcover_board(()))
        case("cctvcover_count_negative",
             lambda: cctvcover_board((CctvcoverRow("probe", -1, 0),)))
        case("cctvcover_floor_range",
             lambda: cctvcover_board((CctvcoverRow("probe", 10, 5),),
                                    cctvcover_floor_bp=10001))
