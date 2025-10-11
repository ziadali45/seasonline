"""Matchday revenue mix: tickets, hospitality, concessions.

Declared matchday income lines are judged as a mix so
dependence on one line is visible; per-attendee yield is
exact cents against declared attendance.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("RevenueBoard", "RevenueLine", "RevenueStream", "revenue_board")


class RevenueStream(NamedTuple):
    """One declared matchday income line."""

    revenue_stream: str
    revenue_cents: int


class RevenueLine(NamedTuple):
    """Share verdict for one income line."""

    revenue_line_stream: str
    revenue_line_share_bp: int
    revenue_line_verdict: str


class RevenueBoard(NamedTuple):
    """Matchday mix with per-attendee yield."""

    revenue_lines: tuple[RevenueLine, ...]
    revenue_total_cents: int
    revenue_per_attendee_cents: int
    revenue_verdict: str


def revenue_board(streams: Sequence[RevenueStream], *, attendance: int,
                  concentration_cap_bp: int = 7000) -> RevenueBoard:
    """Matchday revenue mix and concentration."""
    refuse_empty(streams, "revenue_no_streams",
                 "no revenue streams declared")
    refuse_negative("revenue_attendance_negative", "attendance",
                    attendance)
    total = 0
    for stream in streams:
        refuse_negative("revenue_amount_negative",
                        f"stream {stream.revenue_stream!r}",
                        stream.revenue_cents)
        total += stream.revenue_cents
    lines: list[RevenueLine] = []
    concentrated = False
    for stream in streams:
        share_bp = basis_points_of(stream.revenue_cents, total)
        verdict = ("concentrated" if share_bp > concentration_cap_bp
                   else "balanced")
        concentrated = concentrated or verdict == "concentrated"
        lines.append(RevenueLine(stream.revenue_stream, share_bp, verdict))
    lines.sort(key=lambda line: -line.revenue_line_share_bp)
    return RevenueBoard(
        tuple(lines), total,
        total // attendance if attendance else 0,
        "concentrated_mix" if concentrated else "balanced_mix")
