"""Sponsor cash forecast, deferred summary and package coverage.

Split from ``sponsor_recognition`` at the forecast seam:
recognition judges elapsed coverage; these lines project
cash, deferred release, renewal exposure and billing
coverage.  Money is USD integer cents; malformed facts
refuse with stable codes.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _recognition_bad
from seasonline.money import basis_points_of
from seasonline.sponsor_recognition import (
    recognition_schedule,
    sponsor_recognition,
)
from seasonline.timeutil import parse_date


class CashForecastMonth(NamedTuple):
    """Expected sponsor receipts inside one calendar month."""

    forecast_month_start: date
    forecast_due_cents: int
    forecast_overdue_cents: int
    forecast_cumulative_cents: int
    forecast_sponsors: tuple[str, ...]


def sponsor_cash_forecast(sponsors: Sequence[tuple[str, int, int, str, str, int]], *,
        as_of: str, horizon_months: int = 6) -> tuple[CashForecastMonth, ...]:
    """Expected sponsor cash by month from unpaid package balances.

    Each sponsor is ``(name, package, paid, starts_on, ends_on,
    instalments)``; the unpaid remainder spreads over the
    remaining instalment dates implied by an even schedule from
    the window start, using the same exact split as billing.
    Amounts already due at ``as_of`` land in the first forecast
    month as overdue, never dropped for being late.  Fully paid
    sponsors contribute nothing and are not named.  Months with
    no expected cash inside the horizon still appear, so a dry
    month reads as zero rather than missing.
    """
    from seasonline.money import split_cents
    from seasonline.timeutil import add_months

    _recognition_bad(not sponsors, "forecast_sponsors_empty", "at least one sponsor is required")
    _recognition_bad(not 1 <= horizon_months <= 24, "forecast_horizon",
                     "forecast horizon must lie in 1..24 months")
    forecast_day = parse_date(as_of, field="as_of")
    forecast_first = date(forecast_day.year, forecast_day.month, 1)
    forecast_buckets: dict[date, list[int]] = {}
    forecast_names: dict[date, set[str]] = {}
    for (forecast_name, forecast_package, forecast_paid, forecast_starts,
         forecast_ends, forecast_count) in sponsors:
        _recognition_bad(not forecast_name.strip(), "forecast_sponsor_blank",
                         "sponsor must be named")
        _recognition_bad(forecast_package < 0 or forecast_paid < 0, "forecast_amount_negative",
                         "sponsor amounts must not be negative")
        _recognition_bad(forecast_paid > forecast_package, "forecast_overpaid",
                         "paid beyond the package price")
        _recognition_bad(not 1 <= forecast_count <= 24, "forecast_instalment_count",
                         "instalment count must lie in 1..24")
        if forecast_package == forecast_paid:
            continue  # settled: no cash to forecast
        forecast_start = parse_date(forecast_starts, field="starts_on")
        forecast_end = parse_date(forecast_ends, field="ends_on")
        _recognition_bad(forecast_start > forecast_end,
                         "forecast_window", "package starts after it ends")
        forecast_amounts = split_cents(forecast_package, forecast_count)
        forecast_span_months = max(1, (forecast_end.year - forecast_start.year) * 12
            + forecast_end.month - forecast_start.month)
        forecast_interval = max(1, forecast_span_months // forecast_count)
        forecast_paid_left = forecast_paid
        for forecast_index, forecast_amount in enumerate(forecast_amounts):
            forecast_covered = min(forecast_amount, forecast_paid_left)
            forecast_paid_left -= forecast_covered
            forecast_owed = forecast_amount - forecast_covered
            if forecast_owed <= 0:
                continue  # paid cash covers the earliest instalments
            forecast_due = add_months(forecast_start, forecast_index * forecast_interval)
            forecast_overdue = forecast_due < forecast_day
            forecast_month = (forecast_first if forecast_overdue
                              else date(forecast_due.year, forecast_due.month, 1))
            forecast_bucket = forecast_buckets.setdefault(forecast_month, [0, 0])
            forecast_bucket[0] += forecast_owed
            forecast_bucket[1] += forecast_owed if forecast_overdue else 0
            forecast_names.setdefault(forecast_month, set()).add(forecast_name)
    forecast_lines: list[CashForecastMonth] = []
    forecast_cumulative = 0
    for forecast_offset in range(horizon_months):
        forecast_month = add_months(forecast_first, forecast_offset)
        forecast_due_cents, forecast_overdue_cents = forecast_buckets.get(forecast_month, [0, 0])
        forecast_cumulative += forecast_due_cents
        forecast_lines.append(CashForecastMonth(forecast_month_start=forecast_month,
            forecast_due_cents=forecast_due_cents, forecast_overdue_cents=forecast_overdue_cents,
            forecast_cumulative_cents=forecast_cumulative, forecast_sponsors=tuple(sorted(
                forecast_names.get(forecast_month, ())))))
    return tuple(forecast_lines)


class DeferredSummary(NamedTuple):
    """Deferred sponsor revenue across dated packages at a date."""

    deferred_sponsors: int
    deferred_package_cents: int
    deferred_recognised_cents: int
    deferred_deferred_cents: int
    deferred_recognised_basis_points: int
    deferred_next_month_cents: int
    deferred_verdict: str


def deferred_summary(sponsors: Sequence[tuple[str, int, str, str]], *, as_of: str
        ) -> DeferredSummary:
    """Deferred revenue roll-up over dated sponsor packages.

    Each sponsor is ``(name, package, starts_on, ends_on)``.
    Next-month cents is revenue the schedules recognise in the
    calendar month after ``as_of`` -- the release already baked
    into next month's accounts.  The verdict is ``early`` under
    a quarter recognised, ``midway`` under three quarters, and
    ``late`` beyond, so a board reads season progress in one
    word beside the exact cents.
    """
    _recognition_bad(not sponsors, "deferred_sponsors_empty", "at least one sponsor is required")
    deferred_day = parse_date(as_of, field="as_of")
    deferred_package = 0
    deferred_recognised = 0
    deferred_next = 0
    for deferred_name, deferred_amount, deferred_starts, deferred_ends \
            in sponsors:
        _recognition_bad(not deferred_name.strip(), "deferred_sponsor_blank",
                         "sponsor must be named")
        deferred_package += deferred_amount
        deferred_recognised += sponsor_recognition(
            deferred_amount, 0, 0, starts_on=deferred_starts, ends_on=deferred_ends,
            as_of=as_of).recognition_recognised_cents
        for deferred_month in recognition_schedule(deferred_amount, starts_on=deferred_starts,
                ends_on=deferred_ends):
            deferred_month_key = (deferred_month.month_start.year, deferred_month.month_start.month)
            deferred_next_key = (deferred_day.year + deferred_day.month // 12,
                deferred_day.month % 12 + 1)
            if deferred_month_key == deferred_next_key:
                deferred_next += deferred_month.month_recognised_cents
    deferred_share = basis_points_of(deferred_recognised, deferred_package)
    deferred_verdict = ("early" if deferred_share < 2_500
                        else "midway" if deferred_share < 7_500 else "late")
    return DeferredSummary(deferred_sponsors=len(sponsors),
        deferred_package_cents=deferred_package, deferred_recognised_cents=deferred_recognised,
        deferred_deferred_cents=deferred_package - deferred_recognised,
        deferred_recognised_basis_points=deferred_share, deferred_next_month_cents=deferred_next,
        deferred_verdict=deferred_verdict)


class RenewalRiskLine(NamedTuple):
    """Renewal exposure for one expiring sponsor package."""

    renewal_sponsor: str
    renewal_package_cents: int
    renewal_paid_cents: int
    renewal_days_left: int
    renewal_unpaid_basis_points: int
    renewal_verdict: str


def renewal_risk_lines(sponsors: Sequence[tuple[str, int, int, str]], *, as_of: str,
        horizon_days: int = 60) -> tuple[RenewalRiskLine, ...]:
    """Packages expiring inside the horizon, worst exposure first.

    Each sponsor is ``(name, package, paid, ends_on)``.  Only
    packages ending from ``as_of`` through the horizon appear;
    expired and distant packages are other boards' business.
    The verdict is ``at_risk`` when over half the package is
    still unpaid inside thirty days of expiry, ``watch`` when
    any balance remains, and ``settled`` when paid in full, so
    renewal talks start with the sponsors who still owe.
    """
    _recognition_bad(not sponsors, "renewal_sponsors_empty", "at least one sponsor is required")
    _recognition_bad(not 1 <= horizon_days <= 365, "renewal_horizon",
                     "renewal horizon must lie in 1..365 days")
    renewal_day = parse_date(as_of, field="as_of")
    renewal_lines: list[RenewalRiskLine] = []
    for renewal_name, renewal_package, renewal_paid, renewal_ends \
            in sponsors:
        _recognition_bad(not renewal_name.strip(), "renewal_sponsor_blank", "sponsor must be named")
        _recognition_bad(renewal_package <= 0, "renewal_package", "package must be positive")
        _recognition_bad(not 0 <= renewal_paid <= renewal_package, "renewal_paid",
                         "paid must lie within the package")
        renewal_days_left = (parse_date(renewal_ends, field="ends_on") - renewal_day).days
        if not 0 <= renewal_days_left <= horizon_days:
            continue  # expired or beyond the renewal horizon
        renewal_unpaid = basis_points_of(renewal_package - renewal_paid, renewal_package)
        renewal_verdict = ("at_risk" if renewal_days_left <= 30
            and renewal_unpaid > 5_000
            else "watch" if renewal_unpaid else "settled")
        renewal_lines.append(RenewalRiskLine(renewal_sponsor=renewal_name,
            renewal_package_cents=renewal_package, renewal_paid_cents=renewal_paid,
            renewal_days_left=renewal_days_left, renewal_unpaid_basis_points=renewal_unpaid,
            renewal_verdict=renewal_verdict))
    renewal_rank = {"at_risk": 0, "watch": 1, "settled": 2}
    return tuple(sorted(renewal_lines, key=lambda row: (
        renewal_rank[row.renewal_verdict], row.renewal_days_left, row.renewal_sponsor)))


class PackageCoverageLine(NamedTuple):
    """Billing and cash coverage of one sponsor package."""

    coverage_sponsor: str
    coverage_package_cents: int
    coverage_invoiced_basis_points: int
    coverage_paid_basis_points: int
    coverage_unbilled_cents: int
    coverage_unpaid_cents: int
    coverage_verdict: str


def package_coverage_lines(
        sponsors: Sequence[tuple[str, int, int, int]]
        ) -> tuple[PackageCoverageLine, ...]:
    """How far billing and cash have covered each package.

    Each sponsor is ``(name, package, invoiced, paid)``.
    Unbilled and unpaid are signed, never clamped: invoicing
    beyond the package names a negative unbilled balance.
    The verdict is ``over_billed`` past the package,
    ``fully_covered`` when paid in full, ``billing_lagging``
    under half invoiced, ``cash_lagging`` when invoiced ahead
    of cash by a quarter of the package, and ``progressing``
    otherwise.  Rows sort worst verdict first, then sponsor.
    """
    _recognition_bad(not sponsors, "coverage_sponsors_empty",
                     "at least one sponsor is required")
    coverage_lines: list[PackageCoverageLine] = []
    for coverage_name, coverage_package, coverage_invoiced, \
            coverage_paid in sponsors:
        _recognition_bad(not coverage_name.strip(),
                         "coverage_sponsor_blank",
                         "sponsor must be named")
        _recognition_bad(coverage_package <= 0, "coverage_package",
                         "package must be positive")
        _recognition_bad(min(coverage_invoiced, coverage_paid) < 0,
                         "coverage_amount_negative",
                         "coverage amounts must not be negative")
        coverage_invoiced_bp = basis_points_of(coverage_invoiced,
                                               coverage_package)
        coverage_paid_bp = basis_points_of(coverage_paid,
                                           coverage_package)
        coverage_verdict = (
            "over_billed" if coverage_invoiced > coverage_package
            else "fully_covered" if coverage_paid >= coverage_package
            else "billing_lagging" if coverage_invoiced_bp < 5_000
            else "cash_lagging"
            if coverage_invoiced_bp - coverage_paid_bp > 2_500
            else "progressing")
        coverage_lines.append(PackageCoverageLine(
            coverage_sponsor=coverage_name,
            coverage_package_cents=coverage_package,
            coverage_invoiced_basis_points=coverage_invoiced_bp,
            coverage_paid_basis_points=coverage_paid_bp,
            coverage_unbilled_cents=coverage_package - coverage_invoiced,
            coverage_unpaid_cents=coverage_package - coverage_paid,
            coverage_verdict=coverage_verdict))
    coverage_rank = {"over_billed": 0, "billing_lagging": 1,
                     "cash_lagging": 2, "progressing": 3,
                     "fully_covered": 4}
    return tuple(sorted(coverage_lines, key=lambda row: (
        coverage_rank[row.coverage_verdict], row.coverage_sponsor)))
