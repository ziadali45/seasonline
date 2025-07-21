"""Volunteer retention across seasons.

Recruiting replaces leavers at training cost; retention is
judged on declared returning/new/lapsed counts with the
returning share and the recruitment needed to hold corps size
stated exactly.
"""

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _retain_bad
from seasonline.errors import refuse_negative
from seasonline.money import basis_points_of

__all__ = ("RetentionBoard", "retention_board")


class RetentionBoard(NamedTuple):
    """One season's volunteer retention picture."""

    retention_previous: int
    retention_returning: int
    retention_new: int
    retention_lapsed: int
    retention_current: int
    retention_rate_bp: int
    retention_recruits_to_hold: int
    retention_verdict: str


def retention_board(*, previous: int, returning: int, new: int,
                    target_rate_bp: int = 7000) -> RetentionBoard:
    """Returning share and recruitment gap for one corps."""
    refuse_negative("retention_count_negative", "volunteer corps",
                    previous, returning, new)
    _retain_bad(not previous, "retention_no_previous",
                "previous corps size must be positive")
    _retain_bad(returning > previous, "retention_returning_exceeds",
                "returning volunteers exceed the previous corps")
    lapsed = previous - returning
    current = returning + new
    rate_bp = basis_points_of(returning, previous)
    verdict = ("shrinking" if current < previous
               else "below_target" if rate_bp < target_rate_bp
               else "retaining")
    return RetentionBoard(previous, returning, new, lapsed, current,
                          rate_bp, max(0, previous - current), verdict)
