"""Steward briefing completion against plan board."""

from seasonline.matchday_steward_briefings import (
    StewardbriefRow,
    stewardbrief_board,
    stewardbrief_summary,
)
from tests.factories import refusal_batch


def test_stewardbrief_rates_binding_and_summary() -> None:
    board = stewardbrief_board((
        StewardbriefRow("gate a", 21, 18),
        StewardbriefRow("gate b", 10, 12),
        StewardbriefRow("gate c", 11, 11),
    ))
    assert [line.stewardbrief_line_rate_bp
            for line in board.stewardbrief_lines] == [8571, 12000, 10000]
    assert [line.stewardbrief_line_verdict
            for line in board.stewardbrief_lines] == [
        'stewardbrief_missed',
        'stewardbrief_partial',
        'stewardbrief_held']
    assert board.stewardbrief_binding == "gate b"
    assert board.stewardbrief_overall_bp == 9761
    assert board.stewardbrief_total_variance == -1
    summary = stewardbrief_summary(board)
    assert summary.stewardbrief_summary_verdict == "stewardbrief_summary_watch"
    assert summary.stewardbrief_summary_binding == "gate b"
    assert summary.stewardbrief_summary_overall_bp == 9761


def test_stewardbrief_refusals() -> None:
    with refusal_batch("stewardbrief_refusals") as case:
        case("stewardbrief_no_rows", lambda: stewardbrief_board(()))
        case("stewardbrief_count_negative",
             lambda: stewardbrief_board((StewardbriefRow("probe", -1, 0),)))
        case("stewardbrief_floor_range",
             lambda: stewardbrief_board((StewardbriefRow("probe", 10, 5),),
                                    stewardbrief_floor_bp=10001))
