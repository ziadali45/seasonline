"""Youth breakthrough rate by academy cohort board."""

from seasonline.history_youth_breakthrough import (
    BreakthroughRow,
    breakthrough_board,
    breakthrough_summary,
)
from tests.factories import board_refusals


def test_breakthrough_rates_binding_and_summary() -> None:
    board = breakthrough_board((
        BreakthroughRow("under sixteen", 60, 18),
        BreakthroughRow("under eighteen", 40, 10),
        BreakthroughRow("under twenty one", 25, 8),
    ))
    assert [line.breakthrough_line_rate_bp
            for line in board.breakthrough_lines] == [3000, 2500, 3200]
    assert [line.breakthrough_line_verdict
            for line in board.breakthrough_lines] == [
        'breakthrough_flowing',
        'breakthrough_flowing',
        'breakthrough_flowing']
    assert board.breakthrough_binding == "under sixteen"
    assert board.breakthrough_overall_bp == 1333
    assert board.breakthrough_total_shortfall == 89
    summary = breakthrough_summary(board)
    assert summary.breakthrough_summary_verdict == "breakthrough_summary_watch"
    assert summary.breakthrough_summary_binding == "under sixteen"
    assert summary.breakthrough_summary_overall_bp == 1333


def test_breakthrough_refusals() -> None:
    board_refusals("breakthrough", breakthrough_board, BreakthroughRow)
