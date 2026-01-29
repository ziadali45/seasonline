"""Safeguarding referral speed against target.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ReferralclockBoard", "ReferralclockLine", "ReferralclockRow",
           "ReferralclockSummary", "referralclock_board", "referralclock_summary")


class ReferralclockRow(NamedTuple):
    """Declared safeguarding referral speed against target facts for one row."""

    referralclock_row_name: str
    referralclock_row_target_days: int
    referralclock_row_actual_days: int


class ReferralclockLine(NamedTuple):
    """Judged safeguarding referral speed against target line for one row."""

    referralclock_line_name: str
    referralclock_line_target_days: int
    referralclock_line_actual_days: int
    referralclock_line_rate_bp: int
    referralclock_line_variance: int
    referralclock_line_verdict: str


class ReferralclockBoard(NamedTuple):
    """All safeguarding referral speed against target lines with the binding row named."""

    referralclock_lines: tuple[ReferralclockLine, ...]
    referralclock_binding: str
    referralclock_overall_bp: int
    referralclock_total_variance: int


class ReferralclockSummary(NamedTuple):
    """Headline safeguarding referral speed against target summary for operators."""

    referralclock_summary_verdict: str
    referralclock_summary_binding: str
    referralclock_summary_overall_bp: int


def referralclock_board(rows: Sequence[ReferralclockRow], *,
                   referralclock_floor_bp: int = 10000) -> ReferralclockBoard:
    """Judge safeguarding referral speed against target row by row against the floor."""
    referralclock_judged = judge_board(
        tuple((row.referralclock_row_name, row.referralclock_row_target_days,
               row.referralclock_row_actual_days) for row in rows),
        floor_bp=referralclock_floor_bp,
        verdicts=("referralclock_fast", "referralclock_slow", "referralclock_prompt"),
        prefix="referralclock", against_plan=True)
    return ReferralclockBoard(
        tuple(ReferralclockLine(*line) for line in referralclock_judged.judged_lines),
        referralclock_judged.judged_binding, referralclock_judged.judged_overall_bp,
        referralclock_judged.judged_total_diff)


def referralclock_summary(board: ReferralclockBoard, *,
                   referralclock_floor_bp: int = 10000) -> ReferralclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ReferralclockSummary(
        summary_verdict("referralclock", board.referralclock_overall_bp,
                        referralclock_floor_bp),
        board.referralclock_binding, board.referralclock_overall_bp)
