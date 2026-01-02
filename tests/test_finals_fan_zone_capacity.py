"""Finals fan zone capacity by area board."""

from seasonline.finals_fan_zone_capacity import (
    FanzonefillRow,
    fanzonefill_board,
    fanzonefill_summary,
)
from tests.factories import refusal_batch


def test_fanzonefill_rates_binding_and_summary() -> None:
    board = fanzonefill_board((
        FanzonefillRow("main stage", 5000, 4600),
        FanzonefillRow("food court", 2000, 1300),
        FanzonefillRow("family area", 1500, 1400),
    ))
    assert [line.fanzonefill_line_rate_bp
            for line in board.fanzonefill_lines] == [9200, 6500, 9333]
    assert [line.fanzonefill_line_verdict
            for line in board.fanzonefill_lines] == [
        'fanzonefill_full',
        'fanzonefill_quiet',
        'fanzonefill_full']
    assert board.fanzonefill_binding == "family area"
    assert board.fanzonefill_overall_bp == 8588
    assert board.fanzonefill_total_spare == 1200
    summary = fanzonefill_summary(board)
    assert summary.fanzonefill_summary_verdict == "fanzonefill_summary_strong"
    assert summary.fanzonefill_summary_binding == "family area"
    assert summary.fanzonefill_summary_overall_bp == 8588


def test_fanzonefill_refusals() -> None:
    with refusal_batch("fanzonefill_refusals") as case:
        case("fanzonefill_no_rows", lambda: fanzonefill_board(()))
        case("fanzonefill_count_negative",
             lambda: fanzonefill_board((FanzonefillRow("probe", -1, 0),)))
        case("fanzonefill_floor_range",
             lambda: fanzonefill_board((FanzonefillRow("probe", 10, 5),),
                                    fanzonefill_floor_bp=10001))
