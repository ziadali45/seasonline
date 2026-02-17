"""Subtitle accuracy by programme strand board."""

from seasonline.broadcast_subtitle_accuracy import (
    SubtitlerateRow,
    subtitlerate_board,
    subtitlerate_summary,
)
from tests.factories import board_refusals


def test_subtitlerate_rates_binding_and_summary() -> None:
    board = subtitlerate_board((
        SubtitlerateRow("live match", 2000, 1950),
        SubtitlerateRow("highlights", 1200, 1176),
        SubtitlerateRow("magazine show", 900, 891),
    ))
    assert [line.subtitlerate_line_rate_bp
            for line in board.subtitlerate_lines] == [9750, 9800, 9900]
    assert [line.subtitlerate_line_verdict
            for line in board.subtitlerate_lines] == [
        'subtitlerate_exact',
        'subtitlerate_exact',
        'subtitlerate_exact']
    assert board.subtitlerate_binding == "live match"
    assert board.subtitlerate_overall_bp == 9797
    assert board.subtitlerate_total_failed == 83
    summary = subtitlerate_summary(board)
    assert summary.subtitlerate_summary_verdict == "subtitlerate_summary_strong"
    assert summary.subtitlerate_summary_binding == "live match"
    assert summary.subtitlerate_summary_overall_bp == 9797


def test_subtitlerate_refusals() -> None:
    board_refusals("subtitlerate", subtitlerate_board, SubtitlerateRow)
