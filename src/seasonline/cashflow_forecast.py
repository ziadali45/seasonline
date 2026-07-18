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

__all__ = ("CashflowLine", "ForecastSummary", "MonthForecast", "Shock",
           "forecast", "forecast_summary", "line_amount",
           "lowest_balance_month", "runway_months")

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


class ForecastSummary(NamedTuple):
    """Whole-horizon verdict: totals, lowest month, and runway."""

    opening_cents: int
    closing_cents: int
    total_income_cents: int
    total_expense_cents: int
    total_shock_cents: int
    lowest_month: int
    lowest_balance_cents: int
    negative_months: int
    runway_months: int


def _check_shock(shock: Shock, months: int) -> None:
    if not shock.name.strip():
        raise RefusalError("cashflow_shock_name", "shock name is blank")
    if shock.delta_cents == 0:
        raise RefusalError("cashflow_shock_delta",
                           f"shock {shock.name!r} changes nothing")
    if shock.months < 1:
        raise RefusalError("cashflow_shock_months",
                           f"shock {shock.name!r} lasts no months")
    if not 0 <= shock.start_month < months:
        raise RefusalError("cashflow_shock_start",
                           f"shock {shock.name!r} starts outside the horizon")
    if shock.start_month + shock.months > months:
        raise RefusalError("cashflow_shock_overrun",
                           f"shock {shock.name!r} runs past the horizon")


def forecast(opening_cents: int, lines: tuple[CashflowLine, ...],
             months: int,
             shocks: tuple[Shock, ...] = ()) -> tuple[MonthForecast, ...]:
    """Month-by-month closing balances from the opening balance.

    The opening balance may be negative (a declared overdraft);
    income and expense lines are summed separately so a month's
    composition stays visible beside its net and closing balance.
    """
    if not 1 <= months <= MAX_MONTHS:
        raise RefusalError("cashflow_horizon", "horizon outside 1..120 months")
    if not lines:
        raise RefusalError("cashflow_no_lines", "no lines declared")
    for line in lines:
        _check_line(line)
    names = [line.name for line in lines]
    if len(set(names)) != len(names):
        raise RefusalError("cashflow_duplicate_line", "line names must be unique")
    for shock in shocks:
        _check_shock(shock, months)
    balance = opening_cents
    result = []
    for month in range(months):
        income = sum(line_amount(line, month) for line in lines
                     if line.kind == "income")
        expense = sum(line_amount(line, month) for line in lines
                      if line.kind == "expense")
        shock_total = sum(shock.delta_cents for shock in shocks
                          if shock.start_month <= month
                          < shock.start_month + shock.months)
        net = income - expense + shock_total
        balance += net
        result.append(MonthForecast(month, income, expense, shock_total,
                                    net, balance))
    return tuple(result)


def lowest_balance_month(months: tuple[MonthForecast, ...]) -> MonthForecast:
    """The month closing lowest; the earliest month wins ties."""
    if not months:
        raise RefusalError("cashflow_no_months", "no forecast months")
    return min(months, key=lambda month: (month.closing_cents,
                                          month.month_index))


def runway_months(months: tuple[MonthForecast, ...]) -> int:
    """Full months survived before the balance first closes negative.

    Equals the horizon when the balance never closes negative, so
    callers compare it against the horizon to tell survival apart
    from a balance that merely ends the horizon exactly at zero.
    """
    if not months:
        raise RefusalError("cashflow_no_months", "no forecast months")
    for month in months:
        if month.closing_cents < 0:
            return month.month_index
    return len(months)


def forecast_summary(opening_cents: int, lines: tuple[CashflowLine, ...],
                     months: int,
                     shocks: tuple[Shock, ...] = ()) -> ForecastSummary:
    """Forecast plus its totals, lowest month, and runway verdict."""
    rows = forecast(opening_cents, lines, months, shocks)
    lowest = lowest_balance_month(rows)
    return ForecastSummary(
        opening_cents=opening_cents,
        closing_cents=rows[-1].closing_cents,
        total_income_cents=sum(row.income_cents for row in rows),
        total_expense_cents=sum(row.expense_cents for row in rows),
        total_shock_cents=sum(row.shock_cents for row in rows),
        lowest_month=lowest.month_index,
        lowest_balance_cents=lowest.closing_cents,
        negative_months=sum(1 for row in rows if row.closing_cents < 0),
        runway_months=runway_months(rows),
    )
