"""Sponsor revenue recognition and arrears ageing by fee type.

``sponsorship_renewal`` reconciles package against invoiced and
paid; this module adds the third leg -- recognised revenue, the
share of the package earned by coverage already elapsed at an
explicit ``as_of`` -- and ages open balances by fee type so
sponsor arrears and team-fee arrears never blend into one
undated total.  Money is USD integer cents; recognition floors
once and the deferred remainder is reported beside it.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _recognition_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date


class SponsorRecognition(NamedTuple):
    """Invoiced, paid and recognised legs for one sponsor package."""

    recognition_package_cents: int
    recognition_invoiced_cents: int
    recognition_paid_cents: int
    recognition_recognised_cents: int
    recognition_deferred_cents: int
    recognition_elapsed_days: int
    recognition_total_days: int
    recognition_invoiced_gap_cents: int
    recognition_paid_gap_cents: int
    recognition_verdict: str


def sponsor_recognition(package_cents: int, invoiced_cents: int,
                        paid_cents: int, *, starts_on: str, ends_on: str,
                        as_of: str, tolerance_bp: int = 500) -> SponsorRecognition:
    """Recognised revenue against invoiced and paid at ``as_of``.

    Elapsed coverage clamps to the package window by definition
    (before the start nothing is earned, after the end all of
    it); that is the recognition rule, not a repaired input --
    a reversed window still refuses.  Gaps are signed:
    invoiced-minus-recognised and paid-minus-recognised.  The
    verdict is ``over_invoiced`` when invoicing beats the whole
    package, ``billing_ahead``/``billing_behind`` when the
    invoiced gap exceeds ``tolerance_bp`` of the package either
    way, ``cash_behind`` when billing tracks but cash lags
    recognition beyond tolerance, and ``on_track`` otherwise.
    """
    _recognition_bad(package_cents <= 0, "recognition_package",
                     "recognised package price must be positive cents")
    _recognition_bad(invoiced_cents < 0, "recognition_invoiced",
                     "invoiced total must not be negative")
    _recognition_bad(paid_cents < 0, "recognition_paid", "paid total must not be negative")
    _recognition_bad(not 0 <= tolerance_bp <= 10_000, "recognition_tolerance",
                     "recognition tolerance must lie in 0..10000bp")
    recognition_start = parse_date(starts_on, field="starts_on")
    recognition_end = parse_date(ends_on, field="ends_on")
    recognition_day = parse_date(as_of, field="as_of")
    _recognition_bad(recognition_start > recognition_end,
                     "recognition_window", "package starts after it ends")
    recognition_total = (recognition_end - recognition_start).days + 1
    recognition_elapsed = min(max(
        (recognition_day - recognition_start).days + 1, 0), recognition_total)
    recognition_earned = (package_cents * recognition_elapsed
                          // recognition_total)
    recognition_invoiced_gap = invoiced_cents - recognition_earned
    recognition_paid_gap = paid_cents - recognition_earned
    recognition_tolerance = package_cents * tolerance_bp // 10_000
    recognition_verdict = ("over_invoiced" if invoiced_cents > package_cents
        else "billing_ahead" if recognition_invoiced_gap > recognition_tolerance
        else "billing_behind"
        if recognition_invoiced_gap < -recognition_tolerance
        else "cash_behind" if recognition_paid_gap < -recognition_tolerance
        else "on_track")
    return SponsorRecognition(recognition_package_cents=package_cents,
        recognition_invoiced_cents=invoiced_cents, recognition_paid_cents=paid_cents,
        recognition_recognised_cents=recognition_earned,
        recognition_deferred_cents=package_cents - recognition_earned,
        recognition_elapsed_days=recognition_elapsed, recognition_total_days=recognition_total,
        recognition_invoiced_gap_cents=recognition_invoiced_gap,
        recognition_paid_gap_cents=recognition_paid_gap, recognition_verdict=recognition_verdict)


class OpenBalance(NamedTuple):
    """One open invoice balance under one fee type."""

    balance_fee_type: str
    balance_due_on: date
    balance_cents: int


class AgeingLine(NamedTuple):
    """Arrears ageing buckets for one fee type at a date."""

    ageing_fee_type: str
    ageing_invoices: int
    ageing_current_cents: int
    ageing_1_30_cents: int
    ageing_31_60_cents: int
    ageing_61_90_cents: int
    ageing_over_90_cents: int
    ageing_total_cents: int
    ageing_overdue_basis_points: int
    ageing_verdict: str


def arrears_ageing_by_fee_type(balances: Sequence[OpenBalance], *,
                               as_of: str) -> tuple[AgeingLine, ...]:
    """Age open balances into buckets, split by fee type.

    Buckets count whole days past due at ``as_of``: current (not
    yet due), 1-30, 31-60, 61-90 and over 90.  A fee type is
    ``critical`` when any balance sits over 90 days, ``watch``
    when over a quarter of its money is overdue at all, and
    ``clear`` otherwise.  Rows sort worst verdict first, then
    largest total, then fee type.
    """
    _recognition_bad(not balances, "ageing_balances_empty", "at least one open balance is required")
    _recognition_bad(any(not balance.balance_fee_type.strip()
                         for balance in balances),
                     "ageing_fee_type_blank", "fee type must be named")
    _recognition_bad(any(balance.balance_cents <= 0 for balance in balances),
                     "ageing_balance_nonpositive", "open balance must be positive cents")
    ageing_day = parse_date(as_of, field="as_of")
    ageing_lines: list[AgeingLine] = []
    for ageing_type in sorted({balance.balance_fee_type
                               for balance in balances}):
        ageing_mine = [balance for balance in balances
                       if balance.balance_fee_type == ageing_type]
        ageing_buckets = [0, 0, 0, 0, 0]
        for ageing_balance in ageing_mine:
            ageing_overdue = (ageing_day - ageing_balance.balance_due_on).days
            ageing_index = (0 if ageing_overdue <= 0
                            else 1 if ageing_overdue <= 30
                            else 2 if ageing_overdue <= 60
                            else 3 if ageing_overdue <= 90 else 4)
            ageing_buckets[ageing_index] += ageing_balance.balance_cents
        ageing_total = sum(ageing_buckets)
        ageing_overdue_bp = basis_points_of(ageing_total - ageing_buckets[0], ageing_total)
        ageing_verdict = ("critical" if ageing_buckets[4]
                          else "watch" if ageing_overdue_bp > 2_500
                          else "clear")
        ageing_lines.append(AgeingLine(
            ageing_fee_type=ageing_type, ageing_invoices=len(ageing_mine),
            ageing_current_cents=ageing_buckets[0], ageing_1_30_cents=ageing_buckets[1],
            ageing_31_60_cents=ageing_buckets[2], ageing_61_90_cents=ageing_buckets[3],
            ageing_over_90_cents=ageing_buckets[4], ageing_total_cents=ageing_total,
            ageing_overdue_basis_points=ageing_overdue_bp, ageing_verdict=ageing_verdict))
    ageing_rank = {"critical": 0, "watch": 1, "clear": 2}
    return tuple(sorted(ageing_lines, key=lambda row: (
        ageing_rank[row.ageing_verdict], -row.ageing_total_cents, row.ageing_fee_type)))


class ReconciliationException(NamedTuple):
    """One sponsor money exception needing an operator decision."""

    exception_sponsor: str
    exception_kind: str
    exception_amount_cents: int
    exception_detail: str


def reconciliation_exceptions(sponsors: Sequence[tuple[str, int, int, int, str, str]], *,
        as_of: str, stale_days: int = 30) -> tuple[ReconciliationException, ...]:
    """Exceptions across sponsors: invoiced, paid, recognised legs.

    Each sponsor is ``(name, package, invoiced, paid, starts_on,
    ends_on)``; undated sponsors (blank window) can still raise
    cash exceptions but no recognition ones.  Kinds, worst first:
    ``over_invoiced`` (billed beyond the package),
    ``overpaid`` (cash beyond invoicing), ``uninvoiced_expired``
    (window ended, package never fully invoiced),
    ``recognised_unpaid`` (earned revenue unpaid beyond
    ``stale_days`` of coverage), and ``no_package_billing``
    (invoiced with no package price).  Amounts are the exact
    cents at stake, never netted across sponsors.
    """
    _recognition_bad(not sponsors, "exceptions_sponsors_empty", "at least one sponsor is required")
    _recognition_bad(not 0 <= stale_days <= 365, "exceptions_stale_days",
                     "stale threshold must lie in 0..365 days")
    exception_day = parse_date(as_of, field="as_of")
    exception_lines: list[ReconciliationException] = []
    for (exception_name, exception_package, exception_invoiced,
         exception_paid, exception_starts, exception_ends) in sponsors:
        _recognition_bad(not exception_name.strip(),
                         "exceptions_sponsor_blank", "sponsor must be named")
        _recognition_bad(min(exception_package, exception_invoiced, exception_paid) < 0,
                         "exceptions_amount_negative", "sponsor amounts must not be negative")
        if exception_package == 0 and exception_invoiced > 0:
            exception_lines.append(ReconciliationException(
                exception_name, "no_package_billing", exception_invoiced,
                "invoiced with no package price"))
            continue
        if exception_invoiced > exception_package:
            exception_lines.append(ReconciliationException(exception_name, "over_invoiced",
                exception_invoiced - exception_package, "invoiced beyond the package price"))
        if exception_paid > exception_invoiced:
            exception_lines.append(ReconciliationException(exception_name, "overpaid",
                exception_paid - exception_invoiced, "paid beyond invoicing"))
        if not (exception_starts and exception_ends):
            continue  # undated: no recognition judgement is possible
        exception_recognition = sponsor_recognition(
            exception_package, exception_invoiced, exception_paid,
            starts_on=exception_starts, ends_on=exception_ends, as_of=as_of)
        if (exception_day > parse_date(exception_ends, field="ends_on")
                and exception_invoiced < exception_package):
            exception_lines.append(ReconciliationException(exception_name, "uninvoiced_expired",
                exception_package - exception_invoiced,
                "window ended before the package was invoiced"))
        exception_stale_cents = (exception_package * stale_days
                                 // exception_recognition
                                 .recognition_total_days)
        if (exception_recognition.recognition_paid_gap_cents
                < -exception_stale_cents):
            exception_lines.append(ReconciliationException(exception_name, "recognised_unpaid",
                -exception_recognition.recognition_paid_gap_cents,
                "recognised revenue unpaid beyond the stale threshold"))
    exception_rank = {"over_invoiced": 0, "overpaid": 1,
                      "uninvoiced_expired": 2, "recognised_unpaid": 3, "no_package_billing": 4}
    return tuple(sorted(exception_lines, key=lambda row: (
        exception_rank[row.exception_kind], -row.exception_amount_cents, row.exception_sponsor)))


class RecognitionMonth(NamedTuple):
    """Recognised revenue inside one calendar month of coverage."""

    month_start: date
    month_days_covered: int
    month_recognised_cents: int
    month_cumulative_cents: int
    month_cumulative_basis_points: int


def recognition_schedule(package_cents: int, *, starts_on: str,
                         ends_on: str) -> tuple[RecognitionMonth, ...]:
    """Monthly recognised revenue over a package window.

    Each month earns package times covered days over total days,
    floored per month except the last, which takes the exact
    remainder -- the schedule sums to the package to the cent,
    so deferred revenue at any month end is package minus the
    cumulative line, never a rounding residue.  Partial first
    and last months count only their covered days.
    """
    _recognition_bad(package_cents <= 0, "schedule_package",
                     "scheduled package price must be positive cents")
    schedule_start = parse_date(starts_on, field="starts_on")
    schedule_end = parse_date(ends_on, field="ends_on")
    _recognition_bad(schedule_start > schedule_end, "schedule_window",
                     "package starts after it ends")
    schedule_total_days = (schedule_end - schedule_start).days + 1
    schedule_months: list[tuple[date, int]] = []
    schedule_cursor = schedule_start
    while schedule_cursor <= schedule_end:
        schedule_next_month = (date(schedule_cursor.year + schedule_cursor.month // 12,
                 schedule_cursor.month % 12 + 1, 1))
        schedule_month_end = min(schedule_end, schedule_next_month.fromordinal(
                                     schedule_next_month.toordinal() - 1))
        schedule_months.append((date(schedule_cursor.year, schedule_cursor.month, 1),
            (schedule_month_end - schedule_cursor).days + 1))
        schedule_cursor = schedule_next_month
    schedule_lines: list[RecognitionMonth] = []
    schedule_cumulative = 0
    for schedule_index, (schedule_month, schedule_days) in enumerate(schedule_months):
        if schedule_index == len(schedule_months) - 1:
            schedule_earned = package_cents - schedule_cumulative
        else:
            schedule_earned = (package_cents * schedule_days
                               // schedule_total_days)
        schedule_cumulative += schedule_earned
        schedule_lines.append(RecognitionMonth(
            month_start=schedule_month, month_days_covered=schedule_days,
            month_recognised_cents=schedule_earned, month_cumulative_cents=schedule_cumulative,
            month_cumulative_basis_points=basis_points_of(schedule_cumulative, package_cents)))
    return tuple(schedule_lines)


def deferred_at_month_end(package_cents: int, *, starts_on: str, ends_on: str, as_of: str) -> int:
    """Deferred cents at the end of the month containing ``as_of``.

    Before the window the whole package is deferred; after it,
    nothing is.  Inside it, the schedule's cumulative line for
    that month decides, so the figure ties to the published
    monthly schedule rather than a second pro-rata rule.
    """
    schedule_day = parse_date(as_of, field="as_of")
    schedule_lines = recognition_schedule(package_cents, starts_on=starts_on, ends_on=ends_on)
    schedule_earned = 0
    for schedule_line in schedule_lines:
        if (schedule_line.month_start.year, schedule_line.month_start.month) \
                <= (schedule_day.year, schedule_day.month):
            schedule_earned = schedule_line.month_cumulative_cents
    return package_cents - schedule_earned


class ExceptionKindLine(NamedTuple):
    """Reconciliation exceptions rolled up by kind."""

    kind_name: str
    kind_count: int
    kind_amount_cents: int
    kind_share_basis_points: int
    kind_sponsors: tuple[str, ...]


def exception_kind_lines(exceptions: Sequence[ReconciliationException]
        ) -> tuple[ExceptionKindLine, ...]:
    """Exception totals by kind with share of money at stake.

    Share is basis points of the total exception cents, floored
    per kind; an empty exception list refuses, because a board
    with no exceptions has no shares to report and a fabricated
    zero row would read as a kind that was checked and cleared.
    Rows sort largest amount first, then kind.
    """
    _recognition_bad(not exceptions, "exception_kinds_empty", "at least one exception is required")
    kind_total = sum(row.exception_amount_cents for row in exceptions)
    kind_lines: list[ExceptionKindLine] = []
    for kind_name in sorted({row.exception_kind for row in exceptions}):
        kind_mine = [row for row in exceptions
                     if row.exception_kind == kind_name]
        kind_amount = sum(row.exception_amount_cents for row in kind_mine)
        kind_lines.append(ExceptionKindLine(kind_name=kind_name, kind_count=len(kind_mine),
            kind_amount_cents=kind_amount,
            kind_share_basis_points=basis_points_of(kind_amount, kind_total),
            kind_sponsors=tuple(sorted({row.exception_sponsor for row in kind_mine}))))
    return tuple(sorted(kind_lines, key=lambda row: (-row.kind_amount_cents, row.kind_name)))


class AgeingConcentration(NamedTuple):
    """How concentrated arrears are in the worst fee type."""

    concentration_fee_types: int
    concentration_total_cents: int
    concentration_worst_fee_type: str
    concentration_worst_cents: int
    concentration_worst_basis_points: int
    concentration_overdue_cents: int
    concentration_verdict: str


def ageing_concentration(lines: Sequence[AgeingLine]) -> AgeingConcentration:
    """Arrears concentration across fee types.

    The worst fee type is the largest total, ties to the
    alphabetically first name so the board is stable.  The
    verdict is ``concentrated`` when one fee type holds over
    half the arrears, ``spread`` when no type holds over a
    quarter, and ``balanced`` between -- concentrated arrears
    have one owner to chase, spread arrears are a process
    problem.  Empty lines refuse.
    """
    _recognition_bad(not lines, "concentration_lines_empty", "at least one ageing line is required")
    concentration_total = sum(row.ageing_total_cents for row in lines)
    concentration_worst = max(lines, key=lambda row: (row.ageing_total_cents, tuple(-ord(char)
                                      for char in row.ageing_fee_type)))
    concentration_share = basis_points_of(
        concentration_worst.ageing_total_cents, concentration_total)
    concentration_verdict = ("concentrated" if concentration_share > 5_000
        else "spread" if concentration_share <= 2_500 else "balanced")
    return AgeingConcentration(concentration_fee_types=len(lines),
        concentration_total_cents=concentration_total,
        concentration_worst_fee_type=concentration_worst.ageing_fee_type,
        concentration_worst_cents=concentration_worst.ageing_total_cents,
        concentration_worst_basis_points=concentration_share, concentration_overdue_cents=sum(
            row.ageing_total_cents - row.ageing_current_cents
            for row in lines), concentration_verdict=concentration_verdict)


class PartyBalance(NamedTuple):
    """One open balance naming the billed party and fee type."""

    party_name: str
    party_fee_type: str
    party_due_on: date
    party_cents: int


class PartyAgeingLine(NamedTuple):
    """Arrears ageing for one billed party across fee types."""

    partyageing_name: str
    partyageing_invoices: int
    partyageing_fee_types: tuple[str, ...]
    partyageing_current_cents: int
    partyageing_overdue_cents: int
    partyageing_oldest_days: int
    partyageing_total_cents: int
    partyageing_verdict: str


def arrears_ageing_by_party(balances: Sequence[PartyBalance], *,
                            as_of: str) -> tuple[PartyAgeingLine, ...]:
    """Age open balances per billed party, worst first.

    The fee-type lines say what kind of money is late; the party
    lines say who to chase.  Oldest days is the maximum whole
    days past due (zero when nothing is overdue).  The verdict
    is ``critical`` past ninety days, ``watch`` when any balance
    is overdue, and ``clear`` otherwise.  Rows sort worst
    verdict, then largest overdue, then party name.
    """
    _recognition_bad(not balances, "party_balances_empty", "at least one party balance is required")
    _recognition_bad(any(not balance.party_name.strip()
                         or not balance.party_fee_type.strip()
                         for balance in balances), "party_balance_blank",
                     "party and fee type must be named")
    _recognition_bad(any(balance.party_cents <= 0 for balance in balances),
                     "party_balance_nonpositive", "party balance must be positive cents")
    partyageing_day = parse_date(as_of, field="as_of")
    partyageing_lines: list[PartyAgeingLine] = []
    for partyageing_name in sorted({balance.party_name
                                    for balance in balances}):
        partyageing_mine = [balance for balance in balances
                            if balance.party_name == partyageing_name]
        partyageing_overdue = [balance for balance in partyageing_mine
            if balance.party_due_on < partyageing_day]
        partyageing_oldest = max(((partyageing_day - balance.party_due_on).days
             for balance in partyageing_overdue), default=0)
        partyageing_verdict = ("critical" if partyageing_oldest > 90
            else "watch" if partyageing_overdue else "clear")
        partyageing_lines.append(PartyAgeingLine(partyageing_name=partyageing_name,
            partyageing_invoices=len(partyageing_mine), partyageing_fee_types=tuple(sorted(
                {balance.party_fee_type for balance in partyageing_mine})),
            partyageing_current_cents=sum(balance.party_cents for balance in partyageing_mine
                if balance.party_due_on >= partyageing_day), partyageing_overdue_cents=sum(
                balance.party_cents for balance in partyageing_overdue),
            partyageing_oldest_days=partyageing_oldest, partyageing_total_cents=sum(
                balance.party_cents for balance in partyageing_mine),
            partyageing_verdict=partyageing_verdict))
    partyageing_rank = {"critical": 0, "watch": 1, "clear": 2}
    return tuple(sorted(partyageing_lines, key=lambda row: (
        partyageing_rank[row.partyageing_verdict],
        -row.partyageing_overdue_cents, row.partyageing_name)))


class InstalmentAlignment(NamedTuple):
    """One billing instalment against revenue recognised by then."""

    alignment_number: int
    alignment_due_on: date
    alignment_instalment_cents: int
    alignment_billed_cumulative_cents: int
    alignment_recognised_cents: int
    alignment_gap_cents: int
    alignment_verdict: str


def instalment_alignment(package_cents: int, instalments: Sequence[int],
                         due_dates: Sequence[str], *, starts_on: str,
                         ends_on: str, tolerance_bp: int = 500) -> tuple[InstalmentAlignment, ...]:
    """Billing instalments judged against recognised revenue.

    At each due date, cumulative billed is compared with revenue
    recognised by elapsed coverage: ``ahead`` when billing leads
    recognition beyond ``tolerance_bp`` of the package,
    ``behind`` when it lags beyond it, ``aligned`` inside.
    Instalments must sum to the package exactly -- a schedule
    that bills a different total than the package sold refuses, never prorated into agreement.
    """
    _recognition_bad(package_cents <= 0, "alignment_package",
                     "aligned package price must be positive cents")
    _recognition_bad(not instalments or len(instalments) != len(due_dates),
                     "alignment_schedule_shape", "instalments and due dates must pair up")
    _recognition_bad(any(amount <= 0 for amount in instalments), "alignment_instalment_nonpositive",
                     "instalment must be positive cents")
    _recognition_bad(sum(instalments) != package_cents, "alignment_schedule_total",
                     "instalments must sum to the package price")
    _recognition_bad(not 0 <= tolerance_bp <= 10_000, "alignment_tolerance",
                     "alignment tolerance must lie in 0..10000bp")
    alignment_tolerance = package_cents * tolerance_bp // 10_000
    alignment_lines: list[InstalmentAlignment] = []
    alignment_billed = 0
    alignment_previous: date | None = None
    for alignment_index, (alignment_amount, alignment_due) in enumerate(
            zip(instalments, due_dates, strict=True), start=1):
        alignment_day = parse_date(alignment_due, field="due_on")
        _recognition_bad(alignment_previous is not None
            and alignment_day <= alignment_previous,
            "alignment_due_order", "instalment due dates must increase")
        alignment_previous = alignment_day
        alignment_billed += alignment_amount
        alignment_recognised = sponsor_recognition(
            package_cents, alignment_billed, alignment_billed, starts_on=starts_on, ends_on=ends_on,
            as_of=alignment_day.isoformat()).recognition_recognised_cents
        alignment_gap = alignment_billed - alignment_recognised
        alignment_verdict = ("ahead" if alignment_gap > alignment_tolerance
            else "behind" if alignment_gap < -alignment_tolerance
            else "aligned")
        alignment_lines.append(InstalmentAlignment(
            alignment_number=alignment_index, alignment_due_on=alignment_day,
            alignment_instalment_cents=alignment_amount,
            alignment_billed_cumulative_cents=alignment_billed,
            alignment_recognised_cents=alignment_recognised, alignment_gap_cents=alignment_gap,
            alignment_verdict=alignment_verdict))
    return tuple(alignment_lines)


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
