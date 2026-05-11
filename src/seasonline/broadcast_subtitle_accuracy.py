"""Subtitle accuracy by programme strand.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "SubtitlerateBoard",
    "SubtitlerateLine",
    "SubtitlerateRow",
    "SubtitlerateSummary",
    "subtitlerate_board",
    "subtitlerate_summary",
)

(SubtitlerateRow, SubtitlerateLine, SubtitlerateBoard,
 SubtitlerateSummary, subtitlerate_board,
 subtitlerate_summary) = declare_board(
    "subtitlerate", "Subtitlerate", declared="lines",
    achieved="correct", diff="failed",
    verdicts=('subtitlerate_blank',
              'subtitlerate_erring', 'subtitlerate_exact'),
    floor_bp=9700, module=__name__)
