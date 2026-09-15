"""Travel insurance cover against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TravelcoverBoard", "TravelcoverLine", "TravelcoverRow",
           "TravelcoverSummary", "travelcover_board", "travelcover_summary")


class TravelcoverRow(NamedTuple):
    """Declared travel insurance cover against plan facts for one row."""

    travelcover_row_name: str
    travelcover_row_planned_policies: int
    travelcover_row_active_policies: int


class TravelcoverLine(NamedTuple):
    """Judged travel insurance cover against plan line for one row."""

    travelcover_line_name: str
    travelcover_line_planned_policies: int
    travelcover_line_active_policies: int
    travelcover_line_rate_bp: int
    travelcover_line_variance: int
    travelcover_line_verdict: str


class TravelcoverBoard(NamedTuple):
    """All travel insurance cover against plan lines with the binding row named."""

    travelcover_lines: tuple[TravelcoverLine, ...]
    travelcover_binding: str
    travelcover_overall_bp: int
    travelcover_total_variance: int


class TravelcoverSummary(NamedTuple):
    """Headline travel insurance cover against plan summary for operators."""

    travelcover_summary_verdict: str
    travelcover_summary_binding: str
    travelcover_summary_overall_bp: int


def travelcover_board(rows: Sequence[TravelcoverRow], *,
                   travelcover_floor_bp: int = 10000) -> TravelcoverBoard:
    """Judge travel insurance cover against plan row by row against the floor."""
    travelcover_judged = judge_board(
        tuple((row.travelcover_row_name, row.travelcover_row_planned_policies,
               row.travelcover_row_active_policies) for row in rows),
        floor_bp=travelcover_floor_bp,
        verdicts=("travelcover_lapsed", "travelcover_partial", "travelcover_active"),
        prefix="travelcover", against_plan=True)
    return TravelcoverBoard(
        tuple(TravelcoverLine(*line) for line in travelcover_judged.judged_lines),
        travelcover_judged.judged_binding, travelcover_judged.judged_overall_bp,
        travelcover_judged.judged_total_diff)


def travelcover_summary(board: TravelcoverBoard, *,
                   travelcover_floor_bp: int = 10000) -> TravelcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TravelcoverSummary(
        summary_verdict("travelcover", board.travelcover_overall_bp,
                        travelcover_floor_bp),
        board.travelcover_binding, board.travelcover_overall_bp)
