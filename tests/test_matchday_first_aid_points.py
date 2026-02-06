"""First aid point cover against plan board."""

from seasonline.matchday_first_aid_points import (
    FirstaidpointRow,
    firstaidpoint_board,
    firstaidpoint_summary,
)
from tests.factories import refusal_batch


def test_firstaidpoint_rates_binding_and_summary() -> None:
    board = firstaidpoint_board((
        FirstaidpointRow("gate a", 15, 12),
        FirstaidpointRow("gate b", 10, 12),
        FirstaidpointRow("gate c", 17, 17),
    ))
    assert [line.firstaidpoint_line_rate_bp
            for line in board.firstaidpoint_lines] == [8000, 12000, 10000]
    assert [line.firstaidpoint_line_verdict
            for line in board.firstaidpoint_lines] == [
        'firstaidpoint_dark',
        'firstaidpoint_thin',
        'firstaidpoint_ready']
    assert board.firstaidpoint_binding == "gate b"
    assert board.firstaidpoint_overall_bp == 9761
    assert board.firstaidpoint_total_variance == -1
    summary = firstaidpoint_summary(board)
    assert summary.firstaidpoint_summary_verdict == "firstaidpoint_summary_watch"
    assert summary.firstaidpoint_summary_binding == "gate b"
    assert summary.firstaidpoint_summary_overall_bp == 9761


def test_firstaidpoint_refusals() -> None:
    with refusal_batch("firstaidpoint_refusals") as case:
        case("firstaidpoint_no_rows", lambda: firstaidpoint_board(()))
        case("firstaidpoint_count_negative",
             lambda: firstaidpoint_board((FirstaidpointRow("probe", -1, 0),)))
        case("firstaidpoint_floor_range",
             lambda: firstaidpoint_board((FirstaidpointRow("probe", 10, 5),),
                                    firstaidpoint_floor_bp=10001))
