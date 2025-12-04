"""Youth breakthrough rate by academy cohort.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("BreakthroughBoard", "BreakthroughLine", "BreakthroughRow", "BreakthroughSummary",
           "breakthrough_board", "breakthrough_summary")


class BreakthroughRow(NamedTuple):
    """Declared youth breakthrough rate by academy cohort facts for one row."""

    breakthrough_row_name: str
    breakthrough_row_scholars: int
    breakthrough_row_debutants: int


class BreakthroughLine(NamedTuple):
    """Judged youth breakthrough rate by academy cohort line for one row."""

    breakthrough_line_name: str
    breakthrough_line_scholars: int
    breakthrough_line_debutants: int
    breakthrough_line_rate_bp: int
    breakthrough_line_shortfall: int
    breakthrough_line_verdict: str


class BreakthroughBoard(NamedTuple):
    """All youth breakthrough rate by academy cohort lines with the binding row named."""

    breakthrough_lines: tuple[BreakthroughLine, ...]
    breakthrough_binding: str
    breakthrough_overall_bp: int
    breakthrough_total_shortfall: int


class BreakthroughSummary(NamedTuple):
    """Headline youth breakthrough rate by academy cohort summary for operators."""

    breakthrough_summary_verdict: str
    breakthrough_summary_binding: str
    breakthrough_summary_overall_bp: int


def breakthrough_board(rows: Sequence[BreakthroughRow], *,
                   breakthrough_floor_bp: int = 2000) -> BreakthroughBoard:
    """Judge youth breakthrough rate by academy cohort row by row against the floor."""
    refuse_empty(rows, "breakthrough_no_rows", "no breakthrough rows declared")
    refuse_range(breakthrough_floor_bp, 0, 10000, "breakthrough_floor_range",
                 "breakthrough floor", " basis points")
    judged: list[BreakthroughLine] = []
    for row in rows:
        refuse_negative("breakthrough_count_negative",
                        f"breakthrough row {row.breakthrough_row_name!r}",
                        row.breakthrough_row_scholars, row.breakthrough_row_debutants)
        breakthrough_rate = basis_points_of(row.breakthrough_row_debutants,
                                        row.breakthrough_row_scholars)
        breakthrough_diff = (row.breakthrough_row_scholars
                         - row.breakthrough_row_debutants)
        breakthrough_verdict = (
            "breakthrough_absent" if not row.breakthrough_row_scholars
            else "breakthrough_narrow" if breakthrough_rate < breakthrough_floor_bp
            else "breakthrough_flowing")
        judged.append(BreakthroughLine(row.breakthrough_row_name,
                                row.breakthrough_row_scholars,
                                row.breakthrough_row_debutants, breakthrough_rate,
                                breakthrough_diff, breakthrough_verdict))
    breakthrough_binding_line = max(
        judged, key=lambda line: line.breakthrough_line_shortfall)
    breakthrough_overall = basis_points_of(rows[-1].breakthrough_row_debutants,
                                       rows[0].breakthrough_row_scholars)
    return BreakthroughBoard(tuple(judged),
                       breakthrough_binding_line.breakthrough_line_name,
                       breakthrough_overall,
                       sum(line.breakthrough_line_shortfall for line in judged))


def breakthrough_summary(board: BreakthroughBoard) -> BreakthroughSummary:
    """Headline verdict: overall rate against the declared floor."""
    breakthrough_headline = ("breakthrough_summary_strong"
                         if board.breakthrough_overall_bp >= 2000
                         else "breakthrough_summary_watch")
    return BreakthroughSummary(breakthrough_headline, board.breakthrough_binding,
                        board.breakthrough_overall_bp)
