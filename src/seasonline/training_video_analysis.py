"""Video analysis session delivery against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("VideoanalysisBoard", "VideoanalysisLine", "VideoanalysisRow",
           "VideoanalysisSummary", "videoanalysis_board", "videoanalysis_summary")


class VideoanalysisRow(NamedTuple):
    """Declared video analysis session delivery against plan facts for one row."""

    videoanalysis_row_name: str
    videoanalysis_row_planned_sessions: int
    videoanalysis_row_delivered_sessions: int


class VideoanalysisLine(NamedTuple):
    """Judged video analysis session delivery against plan line for one row."""

    videoanalysis_line_name: str
    videoanalysis_line_planned_sessions: int
    videoanalysis_line_delivered_sessions: int
    videoanalysis_line_rate_bp: int
    videoanalysis_line_variance: int
    videoanalysis_line_verdict: str


class VideoanalysisBoard(NamedTuple):
    """All video analysis session delivery against plan lines with the binding row named."""

    videoanalysis_lines: tuple[VideoanalysisLine, ...]
    videoanalysis_binding: str
    videoanalysis_overall_bp: int
    videoanalysis_total_variance: int


class VideoanalysisSummary(NamedTuple):
    """Headline video analysis session delivery against plan summary for operators."""

    videoanalysis_summary_verdict: str
    videoanalysis_summary_binding: str
    videoanalysis_summary_overall_bp: int


def videoanalysis_board(rows: Sequence[VideoanalysisRow], *,
                   videoanalysis_floor_bp: int = 10000) -> VideoanalysisBoard:
    """Judge video analysis session delivery against plan row by row against the floor."""
    videoanalysis_judged = judge_board(
        tuple((row.videoanalysis_row_name, row.videoanalysis_row_planned_sessions,
               row.videoanalysis_row_delivered_sessions) for row in rows),
        floor_bp=videoanalysis_floor_bp,
        verdicts=("videoanalysis_missed", "videoanalysis_partial", "videoanalysis_delivered"),
        prefix="videoanalysis", against_plan=True)
    return VideoanalysisBoard(
        tuple(VideoanalysisLine(*line) for line in videoanalysis_judged.judged_lines),
        videoanalysis_judged.judged_binding, videoanalysis_judged.judged_overall_bp,
        videoanalysis_judged.judged_total_diff)


def videoanalysis_summary(board: VideoanalysisBoard, *,
                   videoanalysis_floor_bp: int = 10000) -> VideoanalysisSummary:
    """Headline verdict: overall rate against the declared floor."""
    return VideoanalysisSummary(
        summary_verdict("videoanalysis", board.videoanalysis_overall_bp,
                        videoanalysis_floor_bp),
        board.videoanalysis_binding, board.videoanalysis_overall_bp)
