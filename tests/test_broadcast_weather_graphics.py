"""Weather graphics accuracy by feed board."""

from seasonline.broadcast_weather_graphics import (
    WeathergraphicsRow,
    weathergraphics_board,
    weathergraphics_summary,
)
from tests.factories import refusal_batch


def test_weathergraphics_rates_binding_and_summary() -> None:
    board = weathergraphics_board((
        WeathergraphicsRow("world feed", 200, 194),
        WeathergraphicsRow("club feed", 150, 138),
        WeathergraphicsRow("radio feed", 80, 78),
    ))
    assert [line.weathergraphics_line_rate_bp
            for line in board.weathergraphics_lines] == [9700, 9200, 9750]
    assert [line.weathergraphics_line_verdict
            for line in board.weathergraphics_lines] == [
        'weathergraphics_exact',
        'weathergraphics_erring',
        'weathergraphics_exact']
    assert board.weathergraphics_binding == "club feed"
    assert board.weathergraphics_overall_bp == 9534
    assert board.weathergraphics_total_failed == 20
    summary = weathergraphics_summary(board)
    assert summary.weathergraphics_summary_verdict == "weathergraphics_summary_strong"
    assert summary.weathergraphics_summary_binding == "club feed"
    assert summary.weathergraphics_summary_overall_bp == 9534


def test_weathergraphics_refusals() -> None:
    with refusal_batch("weathergraphics_refusals") as case:
        case("weathergraphics_no_rows", lambda: weathergraphics_board(()))
        case("weathergraphics_count_negative",
             lambda: weathergraphics_board((WeathergraphicsRow("probe", -1, 0),)))
        case("weathergraphics_floor_range",
             lambda: weathergraphics_board((WeathergraphicsRow("probe", 10, 5),),
                                    weathergraphics_floor_bp=10001))
