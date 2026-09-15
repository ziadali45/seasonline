"""Kit transport van cover against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("KitvanBoard", "KitvanLine", "KitvanRow",
           "KitvanSummary", "kitvan_board", "kitvan_summary")


class KitvanRow(NamedTuple):
    """Declared kit transport van cover against plan facts for one row."""

    kitvan_row_name: str
    kitvan_row_planned_vans: int
    kitvan_row_deployed_vans: int


class KitvanLine(NamedTuple):
    """Judged kit transport van cover against plan line for one row."""

    kitvan_line_name: str
    kitvan_line_planned_vans: int
    kitvan_line_deployed_vans: int
    kitvan_line_rate_bp: int
    kitvan_line_variance: int
    kitvan_line_verdict: str


class KitvanBoard(NamedTuple):
    """All kit transport van cover against plan lines with the binding row named."""

    kitvan_lines: tuple[KitvanLine, ...]
    kitvan_binding: str
    kitvan_overall_bp: int
    kitvan_total_variance: int


class KitvanSummary(NamedTuple):
    """Headline kit transport van cover against plan summary for operators."""

    kitvan_summary_verdict: str
    kitvan_summary_binding: str
    kitvan_summary_overall_bp: int


def kitvan_board(rows: Sequence[KitvanRow], *,
                   kitvan_floor_bp: int = 10000) -> KitvanBoard:
    """Judge kit transport van cover against plan row by row against the floor."""
    kitvan_judged = judge_board(
        tuple((row.kitvan_row_name, row.kitvan_row_planned_vans,
               row.kitvan_row_deployed_vans) for row in rows),
        floor_bp=kitvan_floor_bp,
        verdicts=("kitvan_absent", "kitvan_thin", "kitvan_ready"),
        prefix="kitvan", against_plan=True)
    return KitvanBoard(
        tuple(KitvanLine(*line) for line in kitvan_judged.judged_lines),
        kitvan_judged.judged_binding, kitvan_judged.judged_overall_bp,
        kitvan_judged.judged_total_diff)


def kitvan_summary(board: KitvanBoard, *,
                   kitvan_floor_bp: int = 10000) -> KitvanSummary:
    """Headline verdict: overall rate against the declared floor."""
    return KitvanSummary(
        summary_verdict("kitvan", board.kitvan_overall_bp,
                        kitvan_floor_bp),
        board.kitvan_binding, board.kitvan_overall_bp)
