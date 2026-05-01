"""Broadcast interview slot fill by window.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "InterviewfillBoard",
    "InterviewfillLine",
    "InterviewfillRow",
    "InterviewfillSummary",
    "interviewfill_board",
    "interviewfill_summary",
)

(InterviewfillRow, InterviewfillLine, InterviewfillBoard,
 InterviewfillSummary, interviewfill_board,
 interviewfill_summary) = declare_board(
    "interviewfill", "Interviewfill", declared="slots",
    achieved="filled", diff="spare",
    verdicts=('interviewfill_empty',
              'interviewfill_quiet', 'interviewfill_full'),
    floor_bp=8000, module=__name__, binding_by_rate=True)
