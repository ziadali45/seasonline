"""Finals weather watch readings within limits board."""

from seasonline.finals_weather_watch import (
    StormwatchRow,
    stormwatch_board,
    stormwatch_summary,
)
from tests.factories import refusal_batch


def test_stormwatch_rates_binding_and_summary() -> None:
    board = stormwatch_board((
        StormwatchRow("wind sensors", 20, 19),
        StormwatchRow("rain gauges", 12, 9),
        StormwatchRow("lightning detectors", 6, 6),
    ))
    assert [line.stormwatch_line_rate_bp
            for line in board.stormwatch_lines] == [9500, 7500, 10000]
    assert [line.stormwatch_line_verdict
            for line in board.stormwatch_lines] == [
        'stormwatch_watched',
        'stormwatch_exposed',
        'stormwatch_watched']
    assert board.stormwatch_binding == "rain gauges"
    assert board.stormwatch_overall_bp == 8947
    assert board.stormwatch_total_failed == 4
    summary = stormwatch_summary(board)
    assert summary.stormwatch_summary_verdict == "stormwatch_summary_watch"
    assert summary.stormwatch_summary_binding == "rain gauges"
    assert summary.stormwatch_summary_overall_bp == 8947


def test_stormwatch_refusals() -> None:
    with refusal_batch("stormwatch_refusals") as case:
        case("stormwatch_no_rows", lambda: stormwatch_board(()))
        case("stormwatch_count_negative",
             lambda: stormwatch_board((StormwatchRow("probe", -1, 0),)))
        case("stormwatch_floor_range",
             lambda: stormwatch_board((StormwatchRow("probe", 10, 5),),
                                    stormwatch_floor_bp=10001))
