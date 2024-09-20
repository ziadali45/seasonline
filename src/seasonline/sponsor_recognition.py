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
                        as_of: str, tolerance_bp: int = 500
                        ) -> SponsorRecognition:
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
    _recognition_bad(paid_cents < 0, "recognition_paid",
                     "paid total must not be negative")
    _recognition_bad(not 0 <= tolerance_bp <= 10_000,
                     "recognition_tolerance",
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
    recognition_verdict = (
        "over_invoiced" if invoiced_cents > package_cents
        else "billing_ahead" if recognition_invoiced_gap > recognition_tolerance
        else "billing_behind"
        if recognition_invoiced_gap < -recognition_tolerance
        else "cash_behind" if recognition_paid_gap < -recognition_tolerance
        else "on_track")
    return SponsorRecognition(
        recognition_package_cents=package_cents,
        recognition_invoiced_cents=invoiced_cents,
        recognition_paid_cents=paid_cents,
        recognition_recognised_cents=recognition_earned,
        recognition_deferred_cents=package_cents - recognition_earned,
        recognition_elapsed_days=recognition_elapsed,
        recognition_total_days=recognition_total,
        recognition_invoiced_gap_cents=recognition_invoiced_gap,
        recognition_paid_gap_cents=recognition_paid_gap,
        recognition_verdict=recognition_verdict)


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
    _recognition_bad(not balances, "ageing_balances_empty",
                     "at least one open balance is required")
    _recognition_bad(any(not balance.balance_fee_type.strip()
                         for balance in balances),
                     "ageing_fee_type_blank", "fee type must be named")
    _recognition_bad(any(balance.balance_cents <= 0 for balance in balances),
                     "ageing_balance_nonpositive",
                     "open balance must be positive cents")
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
        ageing_overdue_bp = basis_points_of(
            ageing_total - ageing_buckets[0], ageing_total)
        ageing_verdict = ("critical" if ageing_buckets[4]
                          else "watch" if ageing_overdue_bp > 2_500
                          else "clear")
        ageing_lines.append(AgeingLine(
            ageing_fee_type=ageing_type, ageing_invoices=len(ageing_mine),
            ageing_current_cents=ageing_buckets[0],
            ageing_1_30_cents=ageing_buckets[1],
            ageing_31_60_cents=ageing_buckets[2],
            ageing_61_90_cents=ageing_buckets[3],
            ageing_over_90_cents=ageing_buckets[4],
            ageing_total_cents=ageing_total,
            ageing_overdue_basis_points=ageing_overdue_bp,
            ageing_verdict=ageing_verdict))
    ageing_rank = {"critical": 0, "watch": 1, "clear": 2}
    return tuple(sorted(ageing_lines, key=lambda row: (
        ageing_rank[row.ageing_verdict], -row.ageing_total_cents,
        row.ageing_fee_type)))
