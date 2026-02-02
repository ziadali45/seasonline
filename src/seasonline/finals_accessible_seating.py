"""Finals accessible seating fill by stand.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("AccessfillBoard", "AccessfillLine", "AccessfillRow",
           "AccessfillSummary", "accessfill_board", "accessfill_summary")


class AccessfillRow(NamedTuple):
    """Declared finals accessible seating fill by stand facts for one row."""

    accessfill_row_name: str
    accessfill_row_spaces: int
    accessfill_row_occupied: int


class AccessfillLine(NamedTuple):
    """Judged finals accessible seating fill by stand line for one row."""

    accessfill_line_name: str
    accessfill_line_spaces: int
    accessfill_line_occupied: int
    accessfill_line_rate_bp: int
    accessfill_line_spare: int
    accessfill_line_verdict: str


class AccessfillBoard(NamedTuple):
    """All finals accessible seating fill by stand lines with the binding row named."""

    accessfill_lines: tuple[AccessfillLine, ...]
    accessfill_binding: str
    accessfill_overall_bp: int
    accessfill_total_spare: int


class AccessfillSummary(NamedTuple):
    """Headline finals accessible seating fill by stand summary for operators."""

    accessfill_summary_verdict: str
    accessfill_summary_binding: str
    accessfill_summary_overall_bp: int


def accessfill_board(rows: Sequence[AccessfillRow], *,
                   accessfill_floor_bp: int = 8000) -> AccessfillBoard:
    """Judge finals accessible seating fill by stand row by row against the floor."""
    accessfill_judged = judge_board(
        tuple((row.accessfill_row_name, row.accessfill_row_spaces,
               row.accessfill_row_occupied) for row in rows),
        floor_bp=accessfill_floor_bp,
        verdicts=("accessfill_empty", "accessfill_quiet", "accessfill_full"),
        prefix="accessfill", binding_by_rate=True)
    return AccessfillBoard(
        tuple(AccessfillLine(*line) for line in accessfill_judged.judged_lines),
        accessfill_judged.judged_binding, accessfill_judged.judged_overall_bp,
        accessfill_judged.judged_total_diff)


def accessfill_summary(board: AccessfillBoard, *,
                   accessfill_floor_bp: int = 8000) -> AccessfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AccessfillSummary(
        summary_verdict("accessfill", board.accessfill_overall_bp,
                        accessfill_floor_bp),
        board.accessfill_binding, board.accessfill_overall_bp)
