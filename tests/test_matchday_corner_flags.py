"""Corner flag and post checks against plan board."""

from seasonline.matchday_corner_flags import (
    CornerflagRow,
    cornerflag_board,
    cornerflag_summary,
)
from tests.factories import refusal_batch


def test_cornerflag_rates_binding_and_summary() -> None:
    board = cornerflag_board((
        CornerflagRow("north stand", 12, 9),
        CornerflagRow("east stand", 10, 12),
        CornerflagRow("south stand", 14, 14),
    ))
    assert [line.cornerflag_line_rate_bp
            for line in board.cornerflag_lines] == [7500, 12000, 10000]
    assert [line.cornerflag_line_verdict
            for line in board.cornerflag_lines] == [
        'cornerflag_failed',
        'cornerflag_partial',
        'cornerflag_passed']
    assert board.cornerflag_binding == "east stand"
    assert board.cornerflag_overall_bp == 9722
    assert board.cornerflag_total_variance == -1
    summary = cornerflag_summary(board)
    assert summary.cornerflag_summary_verdict == "cornerflag_summary_watch"
    assert summary.cornerflag_summary_binding == "east stand"
    assert summary.cornerflag_summary_overall_bp == 9722


def test_cornerflag_refusals() -> None:
    with refusal_batch("cornerflag_refusals") as case:
        case("cornerflag_no_rows", lambda: cornerflag_board(()))
        case("cornerflag_count_negative",
             lambda: cornerflag_board((CornerflagRow("probe", -1, 0),)))
        case("cornerflag_floor_range",
             lambda: cornerflag_board((CornerflagRow("probe", 10, 5),),
                                    cornerflag_floor_bp=10001))
