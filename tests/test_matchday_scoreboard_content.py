"""Scoreboard content cues delivered against plan board."""

from seasonline.matchday_scoreboard_content import (
    ScoreboardcueRow,
    scoreboardcue_board,
    scoreboardcue_summary,
)
from tests.factories import refusal_batch


def test_scoreboardcue_rates_binding_and_summary() -> None:
    board = scoreboardcue_board((
        ScoreboardcueRow("home end", 13, 10),
        ScoreboardcueRow("away end", 15, 17),
        ScoreboardcueRow("main stand", 11, 11),
    ))
    assert [line.scoreboardcue_line_rate_bp
            for line in board.scoreboardcue_lines] == [7692, 11333, 10000]
    assert [line.scoreboardcue_line_verdict
            for line in board.scoreboardcue_lines] == [
        'scoreboardcue_missed',
        'scoreboardcue_partial',
        'scoreboardcue_delivered']
    assert board.scoreboardcue_binding == "away end"
    assert board.scoreboardcue_overall_bp == 9743
    assert board.scoreboardcue_total_variance == -1
    summary = scoreboardcue_summary(board)
    assert summary.scoreboardcue_summary_verdict == "scoreboardcue_summary_watch"
    assert summary.scoreboardcue_summary_binding == "away end"
    assert summary.scoreboardcue_summary_overall_bp == 9743


def test_scoreboardcue_refusals() -> None:
    with refusal_batch("scoreboardcue_refusals") as case:
        case("scoreboardcue_no_rows", lambda: scoreboardcue_board(()))
        case("scoreboardcue_count_negative",
             lambda: scoreboardcue_board((ScoreboardcueRow("probe", -1, 0),)))
        case("scoreboardcue_floor_range",
             lambda: scoreboardcue_board((ScoreboardcueRow("probe", 10, 5),),
                                    scoreboardcue_floor_bp=10001))
