"""Youth travel supervision ratio cover.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("TravelcoverBoard", "TravelcoverLine", "TravelcoverRow",
           "TravelcoverSummary", "travelcover_board", "travelcover_summary")


class TravelcoverRow(NamedTuple):
    """Declared youth travel supervision ratio cover facts for one row."""

    travelcover_row_name: str
    travelcover_row_journeys: int
    travelcover_row_supervised: int


class TravelcoverLine(NamedTuple):
    """Judged youth travel supervision ratio cover line for one row."""

    travelcover_line_name: str
    travelcover_line_journeys: int
    travelcover_line_supervised: int
    travelcover_line_rate_bp: int
    travelcover_line_spare: int
    travelcover_line_verdict: str


class TravelcoverBoard(NamedTuple):
    """All youth travel supervision ratio cover lines with the binding row named."""

    travelcover_lines: tuple[TravelcoverLine, ...]
    travelcover_binding: str
    travelcover_overall_bp: int
    travelcover_total_spare: int


class TravelcoverSummary(NamedTuple):
    """Headline youth travel supervision ratio cover summary for operators."""

    travelcover_summary_verdict: str
    travelcover_summary_binding: str
    travelcover_summary_overall_bp: int


def travelcover_board(rows: Sequence[TravelcoverRow], *,
                   travelcover_floor_bp: int = 9000) -> TravelcoverBoard:
    """Judge youth travel supervision ratio cover row by row against the floor."""
    refuse_empty(rows, "travelcover_no_rows", "no travelcover rows declared")
    refuse_range(travelcover_floor_bp, 0, 10000, "travelcover_floor_range",
                 "travelcover floor", " basis points")
    judged: list[TravelcoverLine] = []
    for row in rows:
        refuse_negative("travelcover_count_negative",
                        f"travelcover row {row.travelcover_row_name!r}",
                        row.travelcover_row_journeys, row.travelcover_row_supervised)
        travelcover_rate = basis_points_of(row.travelcover_row_supervised,
                                        row.travelcover_row_journeys)
        travelcover_diff = (row.travelcover_row_journeys
                         - row.travelcover_row_supervised)
        travelcover_verdict = (
            "travelcover_unsupervised" if not row.travelcover_row_journeys
            else "travelcover_thin" if travelcover_rate < travelcover_floor_bp
            else "travelcover_supervised")
        judged.append(TravelcoverLine(row.travelcover_row_name,
                                row.travelcover_row_journeys,
                                row.travelcover_row_supervised, travelcover_rate,
                                travelcover_diff, travelcover_verdict))
    travelcover_binding_line = max(
        judged, key=lambda line: line.travelcover_line_rate_bp)
    travelcover_overall = basis_points_of(
        sum(row.travelcover_row_supervised for row in rows),
        sum(row.travelcover_row_journeys for row in rows))
    return TravelcoverBoard(tuple(judged),
                       travelcover_binding_line.travelcover_line_name,
                       travelcover_overall,
                       sum(line.travelcover_line_spare for line in judged))


def travelcover_summary(board: TravelcoverBoard) -> TravelcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    travelcover_headline = ("travelcover_summary_strong"
                         if board.travelcover_overall_bp >= 9000
                         else "travelcover_summary_watch")
    return TravelcoverSummary(travelcover_headline, board.travelcover_binding,
                        board.travelcover_overall_bp)
