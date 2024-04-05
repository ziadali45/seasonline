"""Fees reporting views: exact curves, refusals and properties."""

import random
from datetime import date, timedelta

from seasonline.errors import InputError
from seasonline.fees_reporting import InvoiceFacts, assess_collection_curve
from tests.factories import assert_refusals

AS_OF = date(2026, 12, 1)


def _invoice(invoice_id: int, due_on: date, total: int, paid: int = 0,
             credited: int = 0) -> InvoiceFacts:
    return InvoiceFacts(invoice_id, due_on, total, paid, credited,
                        total - paid - credited)


def test_collection_curve_exact_buckets() -> None:
    curve = assess_collection_curve(as_of=AS_OF, invoices=(
        _invoice(1, date(2026, 12, 15), 10000, paid=10000),
        _invoice(2, date(2026, 11, 15), 20000, paid=5000),
        _invoice(3, date(2026, 10, 15), 30000, credited=30000),
        _invoice(4, date(2026, 9, 15), 40000, paid=10000, credited=5000),
        _invoice(5, date(2026, 8, 1), 50000)))
    assert [(bucket.bucket_name, bucket.invoice_count, bucket.balance_cents)
            for bucket in curve.buckets] == [
                ("current", 1, 0), ("overdue_1_30", 1, 15000),
                ("overdue_31_60", 1, 0), ("overdue_61_90", 1, 25000),
                ("overdue_90_plus", 1, 50000)]
    assert (curve.billed_cents, curve.collected_cents) == (150000, 60000)
    assert curve.balance_cents == 90000
    assert curve.collection_basis_points == 4000
    assert curve.buckets[1].collection_basis_points == 2500
    assert curve.oldest_balance_cents == 50000
    assert curve.blockers == ("collection_overdue_90_plus",)


def test_collection_curve_refusals_and_property() -> None:
    def curve_refusal(facts: InvoiceFacts) -> object:
        return lambda: assess_collection_curve(as_of=AS_OF, invoices=(facts,))

    curve_cases = (
        ("collection_total", curve_refusal(InvoiceFacts(1, AS_OF, -1, 0, 0, -1))),
        ("collection_paid", curve_refusal(InvoiceFacts(1, AS_OF, 100, -1, 0, 101))),
        ("collection_credited",
         curve_refusal(InvoiceFacts(1, AS_OF, 100, 0, -1, 101))),
        ("collection_balance",
         curve_refusal(InvoiceFacts(1, AS_OF, 100, 101, 0, -1))),
        ("collection_identity",
         curve_refusal(InvoiceFacts(1, AS_OF, 100, 10, 10, 10))),
    )
    assert_refusals(curve_cases, InputError)
    curve_rng = random.Random(20261231)
    for _curve_trial in range(150):
        rows = tuple(_invoice(
            index + 1, AS_OF - timedelta(days=curve_rng.randint(-30, 200)),
            total := curve_rng.randint(0, 50000),
            paid=curve_rng.randint(0, total) if total else 0)
            for index in range(curve_rng.randint(0, 12)))
        judged = assess_collection_curve(as_of=AS_OF, invoices=rows)
        assert sum(bucket.invoice_count for bucket in judged.buckets) == len(rows)
        assert judged.collected_cents + judged.balance_cents == judged.billed_cents
        assert 0 <= judged.collection_basis_points <= 10000


def test_season_collection_domain_board(repo, setup) -> None:
    from seasonline.fees_reporting import season_collection
    from tests.factories import issued_invoice, team_payment

    invoice = issued_invoice(repo, setup, 12000, "2026-09-01")
    team_payment(repo, setup, 3000)
    board = season_collection(repo, int(setup["season"]["id"]),
                              as_of="2026-09-20")
    assert board["season"] == setup["season"]["name"]  # collection board
    assert board["billed_cents"] == 12000
    assert board["collected_cents"] == 3000
    assert board["balance_cents"] == 9000
    assert board["collection_basis_points"] == 2500
    ageing = {row["bucket"]: row for row in board["buckets"]}
    assert ageing["overdue_1_30"]["invoice_count"] == 1
    assert ageing["overdue_1_30"]["balance_cents"] == 9000
    assert invoice["id"] is not None
