"""Incident severity trend across declared periods.

Counts per period are weighted by declared severity weights;
the trend is the weighted rate change between the first and
second halves, stated in basis points, so a fall in minor
incidents cannot mask a rise in serious ones.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _trend_bad
from seasonline.errors import refuse_negative

__all__ = ("IncidentPeriod", "TrendBoard", "trend_board")

SEVERITY_WEIGHTS = {"minor": 1, "moderate": 3, "serious": 8, "critical": 20}


class IncidentPeriod(NamedTuple):
    """Declared incident counts for one period."""

    trend_label: str
    trend_counts: dict[str, int]
    trend_fixtures: int


class TrendBoard(NamedTuple):
    """Weighted incident trend between period halves."""

    trend_periods: int
    trend_weighted_total: int
    trend_first_half_rate_bp: int
    trend_second_half_rate_bp: int
    trend_change_bp: int
    trend_verdict: str


def _weighted(period: IncidentPeriod) -> int:
    total = 0
    for severity, count in period.trend_counts.items():
        _trend_bad(severity not in SEVERITY_WEIGHTS,
                   "trend_severity_unknown",
                   f"severity {severity!r} is not declared")
        refuse_negative("trend_count_negative",
                        f"period {period.trend_label!r}", count)
        total += SEVERITY_WEIGHTS[severity] * count
    return total


def trend_board(periods: Sequence[IncidentPeriod], *,
                tolerance_bp: int = 500) -> TrendBoard:
    """Weighted incidents per fixture, first half vs second."""
    _trend_bad(len(periods) < 2, "trend_too_few_periods",
               "a trend needs at least two periods")
    for period in periods:
        _trend_bad(period.trend_fixtures <= 0, "trend_fixtures_not_positive",
                   f"period {period.trend_label!r} needs fixtures")
    split = len(periods) // 2
    halves = (periods[:split], periods[split:])
    rates = []
    weighted_total = 0
    for half in halves:
        weighted = sum(_weighted(period) for period in half)
        weighted_total += weighted
        fixtures = sum(period.trend_fixtures for period in half)
        rates.append(weighted * 10000 // fixtures)
    change = rates[1] - rates[0]
    verdict = ("worsening" if change > tolerance_bp
               else "improving" if change < -tolerance_bp else "stable")
    return TrendBoard(len(periods), weighted_total, rates[0], rates[1],
                      change, verdict)
