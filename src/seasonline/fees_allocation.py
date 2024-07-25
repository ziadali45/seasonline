"""Money movement: allocation waterfall, refunds, ageing and retries.

Exact integer cents throughout, caller-supplied dates only.  A refund
below zero or a negative arrears balance is refused openly rather
than clamped or netted off.  Refusal helpers are imported from
``fees_planning`` so each guard has one home.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.fees_planning import _fee_refuse, _non_negative
from seasonline.money import allocate_cents


class Component(NamedTuple):
    """One payable slice of an invoice (a late fee or a principal part)."""

    component_id: str
    invoice_id: str
    kind: str  # component kind
    component_due: date
    balance_cents: int

class AllocationResult(NamedTuple):
    """Waterfall outcome; allocations plus unallocated equal the payment."""

    allocations: tuple[tuple[str, str, int], ...]
    remaining: tuple[tuple[str, int], ...]
    unallocated_cents: int

class Refund(NamedTuple):
    """Prorated refund with the day counts that produced it."""

    refund_cents: int
    gross_refund_cents: int
    elapsed_days: int
    unused_days: int
    season_days: int

class Ageing(NamedTuple):
    """Arrears buckets in cents, with invoice counts in the same order."""

    current_cents: int
    days_1_30_cents: int
    days_31_60_cents: int
    days_61_90_cents: int
    over_90_cents: int
    total_cents: int  # ageing total cents
    bucket_counts: tuple[int, int, int, int, int]

class RetryAttempt(NamedTuple):
    """One direct-debit retry; the amount grows by each retry's fee."""

    attempt_number: int
    attempt_date: date
    attempt_amount_cents: int

def invoice_components(invoice_id: int, due: date, balance_cents: int,
                       late_fee_cents: int) -> tuple[Component, ...]:
    """Split one invoice balance into late-fee and principal components."""
    parts: list[Component] = []
    if late_fee_cents:
        parts.append(Component(f"invoice-{invoice_id}-late-fee",
                               str(invoice_id), "late_fee", due,
                               late_fee_cents))
    principal = balance_cents - late_fee_cents
    if principal:
        parts.append(Component(f"invoice-{invoice_id}-principal",
                               str(invoice_id), "principal", due, principal))
    return tuple(parts)


def allocation_waterfall(payment_cents: int,
                         components: Sequence[Component]) -> AllocationResult:
    """Allocate a payment: late fees first, then principal oldest-first.

    Within each kind, order is due date, then invoice id, then component
    id, so the current instalment is paid only after every older one.
    Overpayment is returned as ``unallocated_cents`` (a credit for the
    caller to record), never spread past a component's balance.
    """
    _non_negative(payment_cents, "allocation_payment", "payment")
    component_ids = [c.component_id for c in components]
    _fee_refuse(len(set(component_ids)) != len(component_ids)
            or any(not item.strip() for item in component_ids),
            "allocation_components", "component ids must be unique and non-blank")
    for component in components:
        _fee_refuse(component.kind not in ("late_fee", "principal"), "allocation_kind",
                f"unknown component kind {component.kind!r}")
        _non_negative(component.balance_cents, "allocation_balance",
                      f"balance of {component.component_id}")
    ordered = sorted(components, key=lambda c: (0 if c.kind == "late_fee" else 1,
                                                c.component_due, c.invoice_id,
                                                c.component_id))
    left = payment_cents
    allocations: list[tuple[str, str, int]] = []
    remaining: dict[str, int] = {}
    for component in ordered:
        paid_here = min(left, component.balance_cents)
        left -= paid_here
        if paid_here:
            allocations.append((component.component_id, component.invoice_id, paid_here))
        remaining[component.component_id] = component.balance_cents - paid_here
    remaining_rows = tuple((c.component_id, remaining[c.component_id]) for c in ordered)
    return AllocationResult(tuple(allocations), remaining_rows, left)

def refund_proration(paid_cents: int, season_start: date, season_end: date,
                     withdrawal: date, *, admin_fee_cents: int = 0) -> Refund:
    """Refund the unused season fraction of what was paid, in exact cents.

    The paid amount is partitioned between elapsed and unused days with
    the largest-remainder method, so refund plus retained value equals
    the payment to the cent.  Withdrawing before the season starts is a
    full refund; after it ends, none.  An admin fee above the gross
    refund is refused rather than clamped to a zero refund.
    """
    _non_negative(paid_cents, "refund_paid", "paid amount")
    _non_negative(admin_fee_cents, "refund_admin", "admin fee")
    season_days = (season_end - season_start).days
    _fee_refuse(season_days <= 0, "refund_season", "season end must follow season start")
    elapsed = min(max((withdrawal - season_start).days, 0), season_days)
    unused = season_days - elapsed
    gross = paid_cents if unused == season_days else allocate_cents(
        paid_cents, [elapsed, unused])[1] if unused else 0
    _fee_refuse(admin_fee_cents > gross, "refund_negative",
            f"admin fee {admin_fee_cents} exceeds gross refund {gross}")
    return Refund(gross - admin_fee_cents, gross, elapsed, unused, season_days)

def arrears_ageing(entries: Sequence[tuple[str, date, int]], *,
                   as_of: date) -> Ageing:
    """Bucket open balances by days overdue at ``as_of``.

    Buckets are current (not yet due, including due today), 1-30, 31-60,
    61-90 and over 90 days.  Zero balances are ignored; a negative
    balance is a credit note, not arrears, and is refused here so the
    two never net off silently inside an ageing report.
    """
    buckets = [0, 0, 0, 0, 0]
    counts = [0, 0, 0, 0, 0]
    seen_invoices: set[str] = set()
    for invoice_id, due, balance in entries:
        _fee_refuse(not invoice_id.strip() or invoice_id in seen_invoices, "ageing_invoice",
                "invoice ids must be unique and non-blank")
        seen_invoices.add(invoice_id)
        _fee_refuse(balance < 0, "ageing_negative",
                f"{invoice_id} balance is negative; record it as credit, not arrears")
        if balance:
            overdue = (as_of - due).days
            index = (0 if overdue <= 0 else 1 if overdue <= 30
                     else 2 if overdue <= 60 else 3 if overdue <= 90 else 4)
            buckets[index] += balance
            counts[index] += 1
    return Ageing(buckets[0], buckets[1], buckets[2], buckets[3], buckets[4],
                  sum(buckets), (counts[0], counts[1], counts[2], counts[3], counts[4]))

def direct_debit_retries(first_failure: date, amount_cents: int, *,
                         max_retries: int, interval_days: int = 3,
                         fee_per_retry_cents: int = 0) -> tuple[RetryAttempt, ...]:
    """Schedule retries after a failed direct debit, on business days only.

    Each retry lands ``interval_days`` after the previous attempt (the
    failure date counts as attempt zero), rolling forward off Saturdays
    and Sundays to Monday -- banks do not present debits at weekends, so
    a weekend date would misstate when money is actually requested.
    Each retry adds its fee to the amount requested.
    """
    _fee_refuse(amount_cents <= 0, "retry_amount", "retry amount must be positive cents")
    _fee_refuse(not 1 <= max_retries <= 10, "retry_count", "max_retries must lie in 1..10")
    _fee_refuse(not 1 <= interval_days <= 14, "retry_interval",
            "interval_days must lie in 1..14")
    _non_negative(fee_per_retry_cents, "retry_fee", "fee per retry")
    attempts: list[RetryAttempt] = []
    cursor = first_failure
    for number in range(1, max_retries + 1):
        cursor = cursor + timedelta(days=interval_days)
        while cursor.weekday() >= 5:
            cursor += timedelta(days=1)
        attempts.append(RetryAttempt(number, cursor,
                                     amount_cents + number * fee_per_retry_cents))
    return tuple(attempts)
