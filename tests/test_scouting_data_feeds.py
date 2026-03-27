"""Scouting data feed availability against plan board."""

from seasonline.scouting_data_feeds import (
    ScoutfeedRow,
    scoutfeed_board,
    scoutfeed_summary,
)
from tests.factories import refusal_batch


def test_scoutfeed_rates_binding_and_summary() -> None:
    board = scoutfeed_board((
        ScoutfeedRow("upper tier", 14, 11),
        ScoutfeedRow("lower tier", 20, 22),
        ScoutfeedRow("hospitality tier", 8, 8),
    ))
    assert [line.scoutfeed_line_rate_bp
            for line in board.scoutfeed_lines] == [7857, 11000, 10000]
    assert [line.scoutfeed_line_verdict
            for line in board.scoutfeed_lines] == [
        'scoutfeed_dark',
        'scoutfeed_thin',
        'scoutfeed_live']
    assert board.scoutfeed_binding == "lower tier"
    assert board.scoutfeed_overall_bp == 9761
    assert board.scoutfeed_total_variance == -1
    summary = scoutfeed_summary(board)
    assert summary.scoutfeed_summary_verdict == "scoutfeed_summary_watch"
    assert summary.scoutfeed_summary_binding == "lower tier"
    assert summary.scoutfeed_summary_overall_bp == 9761


def test_scoutfeed_refusals() -> None:
    with refusal_batch("scoutfeed_refusals") as case:
        case("scoutfeed_no_rows", lambda: scoutfeed_board(()))
        case("scoutfeed_count_negative",
             lambda: scoutfeed_board((ScoutfeedRow("probe", -1, 0),)))
        case("scoutfeed_floor_range",
             lambda: scoutfeed_board((ScoutfeedRow("probe", 10, 5),),
                                    scoutfeed_floor_bp=10001))
