"""Safeguarding referral speed against target.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "referralclock_no_rows", "no referralclock rows declared")
    refuse_range(referralclock_floor_bp, 0, 10000, "referralclock_floor_range",
                 "referralclock floor", " basis points")
    judged: list[ReferralclockLine] = []
    for row in rows:
        refuse_negative("referralclock_count_negative",
                        f"referralclock row {row.referralclock_row_name!r}",
                        row.referralclock_row_target_days, row.referralclock_row_actual_days)
        referralclock_rate = basis_points_of(row.referralclock_row_actual_days,
                                        row.referralclock_row_target_days)
        referralclock_diff = (row.referralclock_row_actual_days
                         - row.referralclock_row_target_days)
        referralclock_verdict = (
            "referralclock_fast" if referralclock_diff < 0
            else "referralclock_slow" if referralclock_diff > 0
            else "referralclock_prompt")
        judged.append(ReferralclockLine(row.referralclock_row_name,
                                row.referralclock_row_target_days,
                                row.referralclock_row_actual_days, referralclock_rate,
                                referralclock_diff, referralclock_verdict))
    referralclock_binding_line = max(
        judged, key=lambda line: line.referralclock_line_variance)
    referralclock_overall = basis_points_of(
        sum(row.referralclock_row_actual_days for row in rows),
        sum(row.referralclock_row_target_days for row in rows))
    return ReferralclockBoard(tuple(judged),
                       referralclock_binding_line.referralclock_line_name,
                       referralclock_overall,
                       sum(line.referralclock_line_variance for line in judged))


def referralclock_summary(board: ReferralclockBoard) -> ReferralclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    referralclock_headline = ("referralclock_summary_strong"
                         if board.referralclock_overall_bp >= 10000
                         else "referralclock_summary_watch")
    return ReferralclockSummary(referralclock_headline, board.referralclock_binding,
                        board.referralclock_overall_bp)
