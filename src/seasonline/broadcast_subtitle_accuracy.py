"""Subtitle accuracy by programme strand.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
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
