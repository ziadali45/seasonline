"""Scoreboard content cues delivered against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ScoreboardcueBoard", "ScoreboardcueLine", "ScoreboardcueRow",
           "ScoreboardcueSummary", "scoreboardcue_board", "scoreboardcue_summary")


class ScoreboardcueRow(NamedTuple):
    """Declared scoreboard content cues delivered against plan facts for one row."""

    scoreboardcue_row_name: str
    scoreboardcue_row_planned_cues: int
    scoreboardcue_row_delivered_cues: int


class ScoreboardcueLine(NamedTuple):
    """Judged scoreboard content cues delivered against plan line for one row."""

    scoreboardcue_line_name: str
    scoreboardcue_line_planned_cues: int
    scoreboardcue_line_delivered_cues: int
    scoreboardcue_line_rate_bp: int
    scoreboardcue_line_variance: int
    scoreboardcue_line_verdict: str


class ScoreboardcueBoard(NamedTuple):
    """All scoreboard content cues delivered against plan lines with the binding row named."""

    scoreboardcue_lines: tuple[ScoreboardcueLine, ...]
    scoreboardcue_binding: str
    scoreboardcue_overall_bp: int
    scoreboardcue_total_variance: int


class ScoreboardcueSummary(NamedTuple):
    """Headline scoreboard content cues delivered against plan summary for operators."""

    scoreboardcue_summary_verdict: str
    scoreboardcue_summary_binding: str
    scoreboardcue_summary_overall_bp: int


def scoreboardcue_board(rows: Sequence[ScoreboardcueRow], *,
                   scoreboardcue_floor_bp: int = 10000) -> ScoreboardcueBoard:
    """Judge scoreboard content cues delivered against plan row by row against the floor."""
    scoreboardcue_judged = judge_board(
        tuple((row.scoreboardcue_row_name, row.scoreboardcue_row_planned_cues,
               row.scoreboardcue_row_delivered_cues) for row in rows),
        floor_bp=scoreboardcue_floor_bp,
        verdicts=("scoreboardcue_missed", "scoreboardcue_partial", "scoreboardcue_delivered"),
        prefix="scoreboardcue", against_plan=True)
    return ScoreboardcueBoard(
        tuple(ScoreboardcueLine(*line) for line in scoreboardcue_judged.judged_lines),
        scoreboardcue_judged.judged_binding, scoreboardcue_judged.judged_overall_bp,
        scoreboardcue_judged.judged_total_diff)


def scoreboardcue_summary(board: ScoreboardcueBoard, *,
                   scoreboardcue_floor_bp: int = 10000) -> ScoreboardcueSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ScoreboardcueSummary(
        summary_verdict("scoreboardcue", board.scoreboardcue_overall_bp,
                        scoreboardcue_floor_bp),
        board.scoreboardcue_binding, board.scoreboardcue_overall_bp)
