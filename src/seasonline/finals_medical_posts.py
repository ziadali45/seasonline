"""Finals medical post fill by zone.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("MedicfillBoard", "MedicfillLine", "MedicfillRow", "MedicfillSummary",
           "medicfill_board", "medicfill_summary")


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
    refuse_empty(rows, "medicfill_no_rows", "no medicfill rows declared")
    refuse_range(medicfill_floor_bp, 0, 10000, "medicfill_floor_range",
                 "medicfill floor", " basis points")
    judged: list[MedicfillLine] = []
    for row in rows:
        refuse_negative("medicfill_count_negative",
                        f"medicfill row {row.medicfill_row_name!r}",
                        row.medicfill_row_posts, row.medicfill_row_medics)
        medicfill_rate = basis_points_of(row.medicfill_row_medics,
                                        row.medicfill_row_posts)
        medicfill_diff = row.medicfill_row_posts - row.medicfill_row_medics
        medicfill_verdict = ("medicfill_unmanned" if not row.medicfill_row_posts
                            else "medicfill_thin" if medicfill_rate < medicfill_floor_bp
                            else "medicfill_covered")
        judged.append(MedicfillLine(row.medicfill_row_name,
                                row.medicfill_row_posts,
                                row.medicfill_row_medics, medicfill_rate,
                                medicfill_diff, medicfill_verdict))
    medicfill_binding_line = max(
        judged, key=lambda line: line.medicfill_line_rate_bp)
    medicfill_overall = basis_points_of(
        sum(row.medicfill_row_medics for row in rows),
        sum(row.medicfill_row_posts for row in rows))
    return MedicfillBoard(tuple(judged),
                       medicfill_binding_line.medicfill_line_name,
                       medicfill_overall,
                       sum(line.medicfill_line_spare for line in judged))


def medicfill_summary(board: MedicfillBoard) -> MedicfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    medicfill_headline = ("medicfill_summary_strong"
                         if board.medicfill_overall_bp >= 9500
                         else "medicfill_summary_watch")
    return MedicfillSummary(medicfill_headline, board.medicfill_binding,
                        board.medicfill_overall_bp)
