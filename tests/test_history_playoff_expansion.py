"""Playoff expansion completion by phase board."""

from seasonline.history_playoff_expansion import (
    PlayoffgrowthRow,
    playoffgrowth_board,
    playoffgrowth_summary,
)
from tests.factories import board_refusals


def test_playoffgrowth_rates_binding_and_summary() -> None:
    board = playoffgrowth_board((
        PlayoffgrowthRow("format design", 10, 10),
        PlayoffgrowthRow("calendar fit", 12, 9),
        PlayoffgrowthRow("broadcast fit", 8, 7),
    ))
    assert [line.playoffgrowth_line_rate_bp
            for line in board.playoffgrowth_lines] == [10000, 7500, 8750]
    assert [line.playoffgrowth_line_verdict
            for line in board.playoffgrowth_lines] == [
        'playoffgrowth_expanding',
        'playoffgrowth_dragging',
        'playoffgrowth_expanding']
    assert board.playoffgrowth_binding == "calendar fit"
    assert board.playoffgrowth_overall_bp == 7000
    assert board.playoffgrowth_total_shortfall == 4
    summary = playoffgrowth_summary(board)
    assert summary.playoffgrowth_summary_verdict == "playoffgrowth_summary_watch"
    assert summary.playoffgrowth_summary_binding == "calendar fit"
    assert summary.playoffgrowth_summary_overall_bp == 7000


def test_playoffgrowth_refusals() -> None:
    board_refusals("playoffgrowth", playoffgrowth_board, PlayoffgrowthRow)
