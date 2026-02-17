"""Weather graphics accuracy by feed board."""

from seasonline.broadcast_weather_graphics import (
    WeathergraphicsRow,
    weathergraphics_board,
    weathergraphics_summary,
)
from tests.factories import board_refusals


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
    board_refusals("weathergraphics", weathergraphics_board, WeathergraphicsRow)
