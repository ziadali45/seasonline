"""Replay latency against production target.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "ReplayclockBoard",
    "ReplayclockLine",
    "ReplayclockRow",
    "ReplayclockSummary",
    "replayclock_board",
    "replayclock_summary",
)

(ReplayclockRow, ReplayclockLine, ReplayclockBoard,
 ReplayclockSummary, replayclock_board,
 replayclock_summary) = declare_board(
    "replayclock", "Replayclock", declared="target_seconds",
    achieved="actual_seconds", diff="variance",
    verdicts=('replayclock_instant',
              'replayclock_lagging', 'replayclock_ready'),
    floor_bp=10000, module=__name__, against_plan=True)
