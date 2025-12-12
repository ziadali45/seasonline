"""Parent engagement reach by age group.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("ParentreachBoard", "ParentreachLine", "ParentreachRow",
           "ParentreachSummary", "parentreach_board", "parentreach_summary")


class ParentreachRow(NamedTuple):
    """Declared parent engagement reach by age group facts for one row."""

    parentreach_row_name: str
    parentreach_row_families: int
    parentreach_row_reached: int


class ParentreachLine(NamedTuple):
    """Judged parent engagement reach by age group line for one row."""

    parentreach_line_name: str
    parentreach_line_families: int
    parentreach_line_reached: int
    parentreach_line_rate_bp: int
    parentreach_line_failed: int
    parentreach_line_verdict: str


class ParentreachBoard(NamedTuple):
    """All parent engagement reach by age group lines with the binding row named."""

    parentreach_lines: tuple[ParentreachLine, ...]
    parentreach_binding: str
    parentreach_overall_bp: int
    parentreach_total_failed: int


class ParentreachSummary(NamedTuple):
    """Headline parent engagement reach by age group summary for operators."""

    parentreach_summary_verdict: str
    parentreach_summary_binding: str
    parentreach_summary_overall_bp: int


def parentreach_board(rows: Sequence[ParentreachRow], *,
                   parentreach_floor_bp: int = 7000) -> ParentreachBoard:
    """Judge parent engagement reach by age group row by row against the floor."""
    refuse_empty(rows, "parentreach_no_rows", "no parentreach rows declared")
    refuse_range(parentreach_floor_bp, 0, 10000, "parentreach_floor_range",
                 "parentreach floor", " basis points")
    judged: list[ParentreachLine] = []
    for row in rows:
        refuse_negative("parentreach_count_negative",
                        f"parentreach row {row.parentreach_row_name!r}",
                        row.parentreach_row_families, row.parentreach_row_reached)
        parentreach_rate = basis_points_of(row.parentreach_row_reached,
                                        row.parentreach_row_families)
        parentreach_diff = (row.parentreach_row_families
                         - row.parentreach_row_reached)
        parentreach_verdict = (
            "parentreach_unreached" if not row.parentreach_row_families
            else "parentreach_partial" if parentreach_rate < parentreach_floor_bp
            else "parentreach_engaged")
        judged.append(ParentreachLine(row.parentreach_row_name,
                                row.parentreach_row_families,
                                row.parentreach_row_reached, parentreach_rate,
                                parentreach_diff, parentreach_verdict))
    parentreach_binding_line = max(
        judged, key=lambda line: line.parentreach_line_failed)
    parentreach_overall = basis_points_of(
        sum(row.parentreach_row_reached for row in rows),
        sum(row.parentreach_row_families for row in rows))
    return ParentreachBoard(tuple(judged),
                       parentreach_binding_line.parentreach_line_name,
                       parentreach_overall,
                       sum(line.parentreach_line_failed for line in judged))


def parentreach_summary(board: ParentreachBoard) -> ParentreachSummary:
    """Headline verdict: overall rate against the declared floor."""
    parentreach_headline = ("parentreach_summary_strong"
                         if board.parentreach_overall_bp >= 7000
                         else "parentreach_summary_watch")
    return ParentreachSummary(parentreach_headline, board.parentreach_binding,
                        board.parentreach_overall_bp)
