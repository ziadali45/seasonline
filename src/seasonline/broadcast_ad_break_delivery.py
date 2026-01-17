"""Advert break delivery against booked spots.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("AdbreakfillBoard", "AdbreakfillLine", "AdbreakfillRow",
           "AdbreakfillSummary", "adbreakfill_board", "adbreakfill_summary")


class AdbreakfillRow(NamedTuple):
    """Declared advert break delivery against booked spots facts for one row."""

    adbreakfill_row_name: str
    adbreakfill_row_spots: int
    adbreakfill_row_delivered: int


class AdbreakfillLine(NamedTuple):
    """Judged advert break delivery against booked spots line for one row."""

    adbreakfill_line_name: str
    adbreakfill_line_spots: int
    adbreakfill_line_delivered: int
    adbreakfill_line_rate_bp: int
    adbreakfill_line_spare: int
    adbreakfill_line_verdict: str


class AdbreakfillBoard(NamedTuple):
    """All advert break delivery against booked spots lines with the binding row named."""

    adbreakfill_lines: tuple[AdbreakfillLine, ...]
    adbreakfill_binding: str
    adbreakfill_overall_bp: int
    adbreakfill_total_spare: int


class AdbreakfillSummary(NamedTuple):
    """Headline advert break delivery against booked spots summary for operators."""

    adbreakfill_summary_verdict: str
    adbreakfill_summary_binding: str
    adbreakfill_summary_overall_bp: int


def adbreakfill_board(rows: Sequence[AdbreakfillRow], *,
                   adbreakfill_floor_bp: int = 9500) -> AdbreakfillBoard:
    """Judge advert break delivery against booked spots row by row against the floor."""
    adbreakfill_judged = judge_board(
        tuple((row.adbreakfill_row_name, row.adbreakfill_row_spots,
               row.adbreakfill_row_delivered) for row in rows),
        floor_bp=adbreakfill_floor_bp,
        verdicts=("adbreakfill_empty", "adbreakfill_short", "adbreakfill_delivered"),
        prefix="adbreakfill", binding_by_rate=True)
    return AdbreakfillBoard(
        tuple(AdbreakfillLine(*line) for line in adbreakfill_judged.judged_lines),
        adbreakfill_judged.judged_binding, adbreakfill_judged.judged_overall_bp,
        adbreakfill_judged.judged_total_diff)


def adbreakfill_summary(board: AdbreakfillBoard, *,
                   adbreakfill_floor_bp: int = 9500) -> AdbreakfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AdbreakfillSummary(
        summary_verdict("adbreakfill", board.adbreakfill_overall_bp,
                        adbreakfill_floor_bp),
        board.adbreakfill_binding, board.adbreakfill_overall_bp)
