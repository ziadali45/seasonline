"""Finals medical post fill by zone.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("MedicfillBoard", "MedicfillLine", "MedicfillRow",
           "MedicfillSummary", "medicfill_board", "medicfill_summary")


class MedicfillRow(NamedTuple):
    """Declared finals medical post fill by zone facts for one row."""

    medicfill_row_name: str
    medicfill_row_posts: int
    medicfill_row_medics: int


class MedicfillLine(NamedTuple):
    """Judged finals medical post fill by zone line for one row."""

    medicfill_line_name: str
    medicfill_line_posts: int
    medicfill_line_medics: int
    medicfill_line_rate_bp: int
    medicfill_line_spare: int
    medicfill_line_verdict: str


class MedicfillBoard(NamedTuple):
    """All finals medical post fill by zone lines with the binding row named."""

    medicfill_lines: tuple[MedicfillLine, ...]
    medicfill_binding: str
    medicfill_overall_bp: int
    medicfill_total_spare: int


class MedicfillSummary(NamedTuple):
    """Headline finals medical post fill by zone summary for operators."""

    medicfill_summary_verdict: str
    medicfill_summary_binding: str
    medicfill_summary_overall_bp: int


def medicfill_board(rows: Sequence[MedicfillRow], *,
                   medicfill_floor_bp: int = 9500) -> MedicfillBoard:
    """Judge finals medical post fill by zone row by row against the floor."""
    medicfill_judged = judge_board(
        tuple((row.medicfill_row_name, row.medicfill_row_posts,
               row.medicfill_row_medics) for row in rows),
        floor_bp=medicfill_floor_bp,
        verdicts=("medicfill_unmanned", "medicfill_thin", "medicfill_covered"),
        prefix="medicfill", binding_by_rate=True)
    return MedicfillBoard(
        tuple(MedicfillLine(*line) for line in medicfill_judged.judged_lines),
        medicfill_judged.judged_binding, medicfill_judged.judged_overall_bp,
        medicfill_judged.judged_total_diff)


def medicfill_summary(board: MedicfillBoard, *,
                   medicfill_floor_bp: int = 9500) -> MedicfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return MedicfillSummary(
        summary_verdict("medicfill", board.medicfill_overall_bp,
                        medicfill_floor_bp),
        board.medicfill_binding, board.medicfill_overall_bp)
