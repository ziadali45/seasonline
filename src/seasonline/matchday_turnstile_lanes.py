"""Turnstile lane openings against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TurnstilelaneBoard", "TurnstilelaneLine", "TurnstilelaneRow",
           "TurnstilelaneSummary", "turnstilelane_board", "turnstilelane_summary")


class TurnstilelaneRow(NamedTuple):
    """Declared turnstile lane openings against plan facts for one row."""

    turnstilelane_row_name: str
    turnstilelane_row_planned_lanes: int
    turnstilelane_row_opened_lanes: int


class TurnstilelaneLine(NamedTuple):
    """Judged turnstile lane openings against plan line for one row."""

    turnstilelane_line_name: str
    turnstilelane_line_planned_lanes: int
    turnstilelane_line_opened_lanes: int
    turnstilelane_line_rate_bp: int
    turnstilelane_line_variance: int
    turnstilelane_line_verdict: str


class TurnstilelaneBoard(NamedTuple):
    """All turnstile lane openings against plan lines with the binding row named."""

    turnstilelane_lines: tuple[TurnstilelaneLine, ...]
    turnstilelane_binding: str
    turnstilelane_overall_bp: int
    turnstilelane_total_variance: int


class TurnstilelaneSummary(NamedTuple):
    """Headline turnstile lane openings against plan summary for operators."""

    turnstilelane_summary_verdict: str
    turnstilelane_summary_binding: str
    turnstilelane_summary_overall_bp: int


def turnstilelane_board(rows: Sequence[TurnstilelaneRow], *,
                   turnstilelane_floor_bp: int = 10000) -> TurnstilelaneBoard:
    """Judge turnstile lane openings against plan row by row against the floor."""
    turnstilelane_judged = judge_board(
        tuple((row.turnstilelane_row_name, row.turnstilelane_row_planned_lanes,
               row.turnstilelane_row_opened_lanes) for row in rows),
        floor_bp=turnstilelane_floor_bp,
        verdicts=("turnstilelane_shut", "turnstilelane_short", "turnstilelane_open"),
        prefix="turnstilelane", against_plan=True)
    return TurnstilelaneBoard(
        tuple(TurnstilelaneLine(*line) for line in turnstilelane_judged.judged_lines),
        turnstilelane_judged.judged_binding, turnstilelane_judged.judged_overall_bp,
        turnstilelane_judged.judged_total_diff)


def turnstilelane_summary(board: TurnstilelaneBoard, *,
                   turnstilelane_floor_bp: int = 10000) -> TurnstilelaneSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TurnstilelaneSummary(
        summary_verdict("turnstilelane", board.turnstilelane_overall_bp,
                        turnstilelane_floor_bp),
        board.turnstilelane_binding, board.turnstilelane_overall_bp)
