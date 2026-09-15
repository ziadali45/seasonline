"""Broadcast graphics accuracy by package board."""

from seasonline.broadcast_graphics_accuracy import (
    GraphicsrateRow,
    graphicsrate_board,
    graphicsrate_summary,
)
from tests.factories import board_refusals


def test_graphicsrate_rates_binding_and_summary() -> None:
    board = graphicsrate_board((
        GraphicsrateRow("lineup graphics", 200, 198),
        GraphicsrateRow("stats graphics", 500, 480),
        GraphicsrateRow("score bugs", 1000, 999),
    ))
    assert [line.graphicsrate_line_rate_bp
            for line in board.graphicsrate_lines] == [9900, 9600, 9990]
    assert [line.graphicsrate_line_verdict
            for line in board.graphicsrate_lines] == [
        'graphicsrate_exact',
        'graphicsrate_erring',
        'graphicsrate_exact']
    assert board.graphicsrate_binding == "stats graphics"
    assert board.graphicsrate_overall_bp == 9864
    assert board.graphicsrate_total_failed == 23
    summary = graphicsrate_summary(board)
    assert summary.graphicsrate_summary_verdict == "graphicsrate_summary_strong"
    assert summary.graphicsrate_summary_binding == "stats graphics"
    assert summary.graphicsrate_summary_overall_bp == 9864


def test_graphicsrate_refusals() -> None:
    board_refusals("graphicsrate", graphicsrate_board, GraphicsrateRow)
