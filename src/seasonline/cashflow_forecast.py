"""Monthly cashflow forecast from declared income and expense lines.

Every line declares a base monthly amount in exact integer cents, a
monthly growth rate in basis points, and a seasonality factor in
basis points for each calendar month (10_000 is a neutral month).
Growth compounds month by month with half-up rounding at each step,
then the month's seasonality factor scales the grown amount, again
half-up.  Scenario shocks are signed cent deltas over a declared
month window.  Nothing is clamped or corrected silently: a bad
declaration is a typed refusal naming the broken rule.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("CashflowLine", "MonthForecast", "Shock", "line_amount")

NEUTRAL_BP = 10_000
MAX_MONTHS = 120


class CashflowLine(NamedTuple):
    """One declared line: base cents, monthly growth, seasonality.

    ``kind`` is ``"income"`` or ``"expense"``; ``seasonality_bp``
    holds exactly twelve factors, January first, applied by
    ``month_index % 12`` so a forecast may start in any month the
    caller treats as index zero's calendar position by rotating
    the tuple before declaring it.
    """

    name: str
    kind: str
    monthly_cents: int
    growth_bp: int = 0
    seasonality_bp: tuple[int, ...] = (NEUTRAL_BP,) * 12


class Shock(NamedTuple):
    """A signed scenario delta over a window of forecast months."""

    name: str
    start_month: int
    months: int
    delta_cents: int


class MonthForecast(NamedTuple):
    """One forecast month: flows in cents and the closing balance."""

    month_index: int
    income_cents: int
    expense_cents: int
    shock_cents: int
    net_cents: int
    closing_cents: int


def _scale(amount: int, bp: int) -> int:
    """``amount`` scaled by ``bp`` basis points, rounded half-up."""
    return (amount * bp + NEUTRAL_BP // 2) // NEUTRAL_BP


def _check_line(line: CashflowLine) -> None:
    if not line.name.strip():
        raise RefusalError("cashflow_line_name", "line name is blank")
    if line.kind not in ("income", "expense"):
        raise RefusalError("cashflow_line_kind",
                           f"line {line.name!r} kind is {line.kind!r}")
    if line.monthly_cents < 0:
        raise RefusalError("cashflow_line_amount",
                           f"line {line.name!r} amount is negative")
    if not -9_000 <= line.growth_bp <= 10_000:
        raise RefusalError("cashflow_growth",
                           f"line {line.name!r} growth outside -9000..10000 bp")
    if len(line.seasonality_bp) != 12:
        raise RefusalError("cashflow_seasonality_length",
                           f"line {line.name!r} needs twelve seasonality factors")
    if any(not 0 <= factor <= 30_000 for factor in line.seasonality_bp):
        raise RefusalError("cashflow_seasonality_range",
                           f"line {line.name!r} seasonality outside 0..30000 bp")


def line_amount(line: CashflowLine, month_index: int) -> int:
    """Exact cents ``line`` contributes in forecast month ``month_index``.

    Month zero is the base amount scaled only by seasonality; each
    later month first compounds one more growth step.  A zero
    seasonality factor is a declared dormant month, not an error.
    """
    _check_line(line)
    if month_index < 0:
        raise RefusalError("cashflow_month_index", "month index is negative")
    amount = line.monthly_cents
    for _ in range(month_index):
        amount = _scale(amount, NEUTRAL_BP + line.growth_bp)
    return _scale(amount, line.seasonality_bp[month_index % 12])
