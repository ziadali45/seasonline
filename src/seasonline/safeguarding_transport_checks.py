"""Youth transport check completion by route.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TransportcoverBoard", "TransportcoverLine", "TransportcoverRow",
           "TransportcoverSummary", "transportcover_board", "transportcover_summary")


class TransportcoverRow(NamedTuple):
    """Declared youth transport check completion by route facts for one row."""

    transportcover_row_name: str
    transportcover_row_journeys: int
    transportcover_row_checked: int


class TransportcoverLine(NamedTuple):
    """Judged youth transport check completion by route line for one row."""

    transportcover_line_name: str
    transportcover_line_journeys: int
    transportcover_line_checked: int
    transportcover_line_rate_bp: int
    transportcover_line_failed: int
    transportcover_line_verdict: str


class TransportcoverBoard(NamedTuple):
    """All youth transport check completion by route lines with the binding row named."""

    transportcover_lines: tuple[TransportcoverLine, ...]
    transportcover_binding: str
    transportcover_overall_bp: int
    transportcover_total_failed: int


class TransportcoverSummary(NamedTuple):
    """Headline youth transport check completion by route summary for operators."""

    transportcover_summary_verdict: str
    transportcover_summary_binding: str
    transportcover_summary_overall_bp: int


def transportcover_board(rows: Sequence[TransportcoverRow], *,
                   transportcover_floor_bp: int = 9500) -> TransportcoverBoard:
    """Judge youth transport check completion by route row by row against the floor."""
    transportcover_judged = judge_board(
        tuple((row.transportcover_row_name, row.transportcover_row_journeys,
               row.transportcover_row_checked) for row in rows),
        floor_bp=transportcover_floor_bp,
        verdicts=("transportcover_unchecked", "transportcover_gaps", "transportcover_checked"),
        prefix="transportcover")
    return TransportcoverBoard(
        tuple(TransportcoverLine(*line) for line in transportcover_judged.judged_lines),
        transportcover_judged.judged_binding, transportcover_judged.judged_overall_bp,
        transportcover_judged.judged_total_diff)


def transportcover_summary(board: TransportcoverBoard, *,
                   transportcover_floor_bp: int = 9500) -> TransportcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TransportcoverSummary(
        summary_verdict("transportcover", board.transportcover_overall_bp,
                        transportcover_floor_bp),
        board.transportcover_binding, board.transportcover_overall_bp)
