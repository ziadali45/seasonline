"""Accessible entrance openings against plan board."""

from seasonline.matchday_accessible_entrances import (
    AccessgateRow,
    accessgate_board,
    accessgate_summary,
)
from tests.factories import refusal_batch


def test_accessgate_rates_binding_and_summary() -> None:
    board = accessgate_board((
        AccessgateRow("first team", 22, 19),
        AccessgateRow("reserve team", 15, 17),
        AccessgateRow("academy team", 8, 8),
    ))
    assert [line.accessgate_line_rate_bp
            for line in board.accessgate_lines] == [8636, 11333, 10000]
    assert [line.accessgate_line_verdict
            for line in board.accessgate_lines] == [
        'accessgate_shut',
        'accessgate_short',
        'accessgate_open']
    assert board.accessgate_binding == "reserve team"
    assert board.accessgate_overall_bp == 9777
    assert board.accessgate_total_variance == -1
    summary = accessgate_summary(board)
    assert summary.accessgate_summary_verdict == "accessgate_summary_watch"
    assert summary.accessgate_summary_binding == "reserve team"
    assert summary.accessgate_summary_overall_bp == 9777


def test_accessgate_refusals() -> None:
    with refusal_batch("accessgate_refusals") as case:
        case("accessgate_no_rows", lambda: accessgate_board(()))
        case("accessgate_count_negative",
             lambda: accessgate_board((AccessgateRow("probe", -1, 0),)))
        case("accessgate_floor_range",
             lambda: accessgate_board((AccessgateRow("probe", 10, 5),),
                                    accessgate_floor_bp=10001))
