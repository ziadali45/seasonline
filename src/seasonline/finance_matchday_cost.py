"""Matchday operating cost against budget.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("MatchcostBoard", "MatchcostLine", "MatchcostRow",
           "MatchcostSummary", "matchcost_board", "matchcost_summary")


class MatchcostRow(NamedTuple):
    """Declared matchday operating cost against budget facts for one row."""

    matchcost_row_name: str
    matchcost_row_budget_cents: int
    matchcost_row_spent_cents: int


class MatchcostLine(NamedTuple):
    """Judged matchday operating cost against budget line for one row."""

    matchcost_line_name: str
    matchcost_line_budget_cents: int
    matchcost_line_spent_cents: int
    matchcost_line_rate_bp: int
    matchcost_line_gap_cents: int
    matchcost_line_verdict: str


class MatchcostBoard(NamedTuple):
    """All matchday operating cost against budget lines with the binding row named."""

    matchcost_lines: tuple[MatchcostLine, ...]
    matchcost_binding: str
    matchcost_overall_bp: int
    matchcost_total_gap_cents: int


class MatchcostSummary(NamedTuple):
    """Headline matchday operating cost against budget summary for operators."""

    matchcost_summary_verdict: str
    matchcost_summary_binding: str
    matchcost_summary_overall_bp: int


def matchcost_board(rows: Sequence[MatchcostRow], *,
                   matchcost_floor_bp: int = 9000) -> MatchcostBoard:
    """Judge matchday operating cost against budget row by row against the floor."""
    matchcost_judged = judge_board(
        tuple((row.matchcost_row_name, row.matchcost_row_budget_cents,
               row.matchcost_row_spent_cents) for row in rows),
        floor_bp=matchcost_floor_bp,
        verdicts=("matchcost_unbudgeted", "matchcost_over", "matchcost_within"),
        prefix="matchcost")
    return MatchcostBoard(
        tuple(MatchcostLine(*line) for line in matchcost_judged.judged_lines),
        matchcost_judged.judged_binding, matchcost_judged.judged_overall_bp,
        matchcost_judged.judged_total_diff)


def matchcost_summary(board: MatchcostBoard, *,
                   matchcost_floor_bp: int = 9000) -> MatchcostSummary:
    """Headline verdict: overall rate against the declared floor."""
    return MatchcostSummary(
        summary_verdict("matchcost", board.matchcost_overall_bp,
                        matchcost_floor_bp),
        board.matchcost_binding, board.matchcost_overall_bp)
