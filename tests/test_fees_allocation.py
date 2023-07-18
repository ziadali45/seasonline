"""Exact-cent tests for allocation, refunds, arrears ageing and retries."""

from collections.abc import Callable
from datetime import date

import pytest

from seasonline.errors import InputError
from seasonline.fees_allocation import (
    Component,
    allocation_waterfall,
    arrears_ageing,
    direct_debit_retries,
    refund_proration,
)
from tests.factories import refused

COMPONENTS = [
    Component("p2", "inv2", "principal", date(2026, 2, 1), 5000),
    Component("f1", "inv1", "late_fee", date(2026, 1, 15), 700),
    Component("p1", "inv1", "principal", date(2026, 1, 1), 4000),
    Component("p3", "inv3", "principal", date(2026, 3, 1), 6000)]
SEASON = (date(2026, 1, 1), date(2026, 4, 1))


def test_waterfall_pays_late_fees_then_oldest_principal() -> None:
    result = allocation_waterfall(8000, COMPONENTS)
    assert result.allocations == (("f1", "inv1", 700), ("p1", "inv1", 4000),
                                  ("p2", "inv2", 3300))
    assert result.remaining == (("f1", 0), ("p1", 0), ("p2", 1700), ("p3", 6000))
    assert result.unallocated_cents == 0


def test_waterfall_overpayment_becomes_unallocated_credit() -> None:
    result = allocation_waterfall(20000, COMPONENTS)
    assert result.allocations[-1] == ("p3", "inv3", 6000)
    assert result.unallocated_cents == 4300
    assert sum(amount for _, _, amount in result.allocations) + 4300 == 20000
    assert all(balance == 0 for _, balance in result.remaining)


def test_waterfall_zero_payment_and_no_components() -> None:
    unpaid = allocation_waterfall(0, COMPONENTS)
    assert unpaid.allocations == ()
    assert unpaid.remaining[0] == ("f1", 700)
    assert allocation_waterfall(2500, []).unallocated_cents == 2500


def test_waterfall_ties_break_by_invoice_then_component() -> None:
    tied = [Component("b_fee", "inv9", "late_fee", date(2026, 1, 10), 100),
            Component("a_fee", "inv9", "late_fee", date(2026, 1, 10), 100),
            Component("c_fee", "inv1", "late_fee", date(2026, 1, 10), 100)]
    ordered = allocation_waterfall(250, tied)
    assert ordered.allocations == (("c_fee", "inv1", 100), ("a_fee", "inv9", 100),
                                   ("b_fee", "inv9", 50))


def test_refund_proration_exact_cents_mid_season() -> None:
    refund = refund_proration(10001, *SEASON, date(2026, 2, 1))
    assert (refund.elapsed_days, refund.unused_days, refund.season_days) == (31, 59, 90)
    assert (refund.gross_refund_cents, refund.refund_cents) == (6556, 6556)
    with_admin = refund_proration(10001, *SEASON, date(2026, 2, 1), admin_fee_cents=556)
    assert with_admin.refund_cents == 6000


def test_refund_boundaries_before_start_and_at_end() -> None:
    early = refund_proration(9000, *SEASON, date(2025, 12, 1), admin_fee_cents=500)
    assert (early.gross_refund_cents, early.refund_cents, early.elapsed_days) == (9000, 8500, 0)
    finished = refund_proration(9000, *SEASON, date(2026, 4, 1))
    assert (finished.refund_cents, finished.unused_days) == (0, 0)
    after = refund_proration(9000, *SEASON, date(2026, 6, 1))
    assert (after.refund_cents, after.elapsed_days) == (0, 90)
    admin_equals_gross = refund_proration(9000, *SEASON, date(2025, 12, 1),
                                          admin_fee_cents=9000)
    assert admin_equals_gross.refund_cents == 0


def test_arrears_ageing_buckets_and_counts() -> None:
    entries = [("i1", date(2026, 3, 1), 1000), ("i2", date(2026, 2, 15), 2000),
               ("i3", date(2026, 1, 20), 3000), ("i4", date(2025, 12, 20), 4000),
               ("i5", date(2025, 11, 1), 5000), ("i6", date(2026, 1, 1), 0)]
    ageing = arrears_ageing(entries, as_of=date(2026, 3, 1))
    assert (ageing.current_cents, ageing.days_1_30_cents) == (1000, 2000)
    assert (ageing.days_31_60_cents, ageing.days_61_90_cents) == (3000, 4000)
    assert (ageing.over_90_cents, ageing.total_cents) == (5000, 15000)
    assert ageing.bucket_counts == (1, 1, 1, 1, 1)


def test_arrears_ageing_day_boundaries() -> None:
    # As of 1 Mar 2026: 30/31, 60/61 and 90/91 days overdue straddle
    # every bucket edge; powers of two identify each landing bucket.
    entries = [("d30", date(2026, 1, 30), 1), ("d31", date(2026, 1, 29), 2),
               ("d60", date(2025, 12, 31), 4), ("d61", date(2025, 12, 30), 8),
               ("d90", date(2025, 12, 1), 16), ("d91", date(2025, 11, 30), 32),
               ("future", date(2026, 3, 2), 64)]
    boundary = arrears_ageing(entries, as_of=date(2026, 3, 1))
    assert boundary.current_cents == 64
    assert (boundary.days_1_30_cents, boundary.days_31_60_cents) == (1, 6)
    assert (boundary.days_61_90_cents, boundary.over_90_cents) == (24, 32)
    assert boundary.bucket_counts == (1, 1, 2, 2, 1)


def test_direct_debit_retries_roll_off_weekends() -> None:
    # Failure Friday 6 Mar 2026; +3 days lands Monday, then Thursday,
    # then Sunday 15 Mar rolling to Monday 16 Mar.  Fees accumulate.
    attempts = direct_debit_retries(date(2026, 3, 6), 7500, max_retries=3,
                                    interval_days=3, fee_per_retry_cents=250)
    assert [(a.attempt_number, a.attempt_date, a.attempt_amount_cents) for a in attempts] == [
        (1, date(2026, 3, 9), 7750), (2, date(2026, 3, 12), 8000),
        (3, date(2026, 3, 16), 8250)]


def test_direct_debit_retry_saturday_landing_and_no_fee() -> None:
    # Failure Wednesday 4 Mar + 3 days is Saturday, presented Monday.
    attempts = direct_debit_retries(date(2026, 3, 4), 4200, max_retries=2)
    assert [(a.attempt_date, a.attempt_amount_cents) for a in attempts] == [
        (date(2026, 3, 9), 4200), (date(2026, 3, 12), 4200)]


@pytest.mark.parametrize(("expected_code", "run"), [
    ("allocation_payment", lambda: allocation_waterfall(-1, COMPONENTS)),
    ("allocation_components", lambda: allocation_waterfall(
        100, [Component("x", "inv1", "principal", date(2026, 1, 1), 100),
              Component("x", "inv2", "principal", date(2026, 1, 2), 100)])),
    ("allocation_kind", lambda: allocation_waterfall(
        100, [Component("x", "inv1", "interest", date(2026, 1, 1), 100)])),
    ("allocation_balance", lambda: allocation_waterfall(
        100, [Component("x", "inv1", "principal", date(2026, 1, 1), -100)])),
    ("refund_paid", lambda: refund_proration(-1, *SEASON, date(2026, 2, 1))),
    ("refund_admin", lambda: refund_proration(9000, *SEASON, date(2026, 2, 1),
                                              admin_fee_cents=-1)),
    ("refund_season", lambda: refund_proration(9000, date(2026, 4, 1), date(2026, 1, 1),
                                               date(2026, 2, 1))),
    ("refund_negative", lambda: refund_proration(9000, *SEASON, date(2026, 4, 1),
                                                 admin_fee_cents=1)),
    ("ageing_invoice", lambda: arrears_ageing(
        [("i1", date(2026, 1, 1), 100), ("i1", date(2026, 1, 2), 100)],
        as_of=date(2026, 3, 1))),
    ("ageing_negative", lambda: arrears_ageing([("i9", date(2026, 2, 1), -100)],
                                               as_of=date(2026, 4, 1))),
    ("retry_amount", lambda: direct_debit_retries(date(2026, 3, 6), 0, max_retries=2)),
    ("retry_count", lambda: direct_debit_retries(date(2026, 3, 6), 1000, max_retries=0)),
    ("retry_interval", lambda: direct_debit_retries(date(2026, 3, 6), 1000, max_retries=2,
                                                    interval_days=15)),
    ("retry_fee", lambda: direct_debit_retries(date(2026, 3, 6), 1000, max_retries=2,
                                               fee_per_retry_cents=-1))])
def test_allocation_refusal_codes(expected_code: str, run: Callable[[], object]) -> None:
    with refused(expected_code, InputError):
        run()
