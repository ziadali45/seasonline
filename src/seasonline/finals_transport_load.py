"""Finals supporter coach loading by route.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("CoachloadBoard", "CoachloadLine", "CoachloadRow", "CoachloadSummary",
           "coachload_board", "coachload_summary")


class CoachloadRow(NamedTuple):
    """Declared finals supporter coach loading by route facts for one row."""

    coachload_row_name: str
    coachload_row_seats: int
    coachload_row_passengers: int


class CoachloadLine(NamedTuple):
    """Judged finals supporter coach loading by route line for one row."""

    coachload_line_name: str
    coachload_line_seats: int
    coachload_line_passengers: int
    coachload_line_rate_bp: int
    coachload_line_spare: int
    coachload_line_verdict: str


class CoachloadBoard(NamedTuple):
    """All finals supporter coach loading by route lines with the binding row named."""

    coachload_lines: tuple[CoachloadLine, ...]
    coachload_binding: str
    coachload_overall_bp: int
    coachload_total_spare: int


class CoachloadSummary(NamedTuple):
    """Headline finals supporter coach loading by route summary for operators."""

    coachload_summary_verdict: str
    coachload_summary_binding: str
    coachload_summary_overall_bp: int


def coachload_board(rows: Sequence[CoachloadRow], *,
                   coachload_floor_bp: int = 8000) -> CoachloadBoard:
    """Judge finals supporter coach loading by route row by row against the floor."""
    refuse_empty(rows, "coachload_no_rows", "no coachload rows declared")
    refuse_range(coachload_floor_bp, 0, 10000, "coachload_floor_range",
                 "coachload floor", " basis points")
    judged: list[CoachloadLine] = []
    for row in rows:
        refuse_negative("coachload_count_negative",
                        f"coachload row {row.coachload_row_name!r}",
                        row.coachload_row_seats, row.coachload_row_passengers)
        coachload_rate = basis_points_of(row.coachload_row_passengers,
                                        row.coachload_row_seats)
        coachload_diff = row.coachload_row_seats - row.coachload_row_passengers
        coachload_verdict = ("coachload_idle" if not row.coachload_row_seats
                            else "coachload_light" if coachload_rate < coachload_floor_bp
                            else "coachload_full")
        judged.append(CoachloadLine(row.coachload_row_name,
                                row.coachload_row_seats,
                                row.coachload_row_passengers, coachload_rate,
                                coachload_diff, coachload_verdict))
    coachload_binding_line = max(
        judged, key=lambda line: line.coachload_line_rate_bp)
    coachload_overall = basis_points_of(
        sum(row.coachload_row_passengers for row in rows),
        sum(row.coachload_row_seats for row in rows))
    return CoachloadBoard(tuple(judged),
                       coachload_binding_line.coachload_line_name,
                       coachload_overall,
                       sum(line.coachload_line_spare for line in judged))


def coachload_summary(board: CoachloadBoard) -> CoachloadSummary:
    """Headline verdict: overall rate against the declared floor."""
    coachload_headline = ("coachload_summary_strong"
                         if board.coachload_overall_bp >= 8000
                         else "coachload_summary_watch")
    return CoachloadSummary(coachload_headline, board.coachload_binding,
                        board.coachload_overall_bp)
