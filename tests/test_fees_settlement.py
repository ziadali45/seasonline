"""Pure settlement plan: exact instalments, slices and blockers."""

import random

from seasonline.errors import InputError
from seasonline.fees_settlement import ArrearsItem, plan_settlement
from tests.factories import refusal_batch

ITEMS = (ArrearsItem(2, "2026-09-01", 6000, 500),
         ArrearsItem(1, "2026-08-01", 4000, 0))


def test_settlement_exact_instalments_and_slices() -> None:
    verdict = plan_settlement(ITEMS, count=3, first_due="2026-10-01",
                              as_of="2026-09-15")
    assert verdict.ok and verdict.total_cents == 10000
    assert [(i.due_date.isoformat(), i.amount_cents)
            for i in verdict.instalments] == [
        ("2026-10-01", 3334), ("2026-11-01", 3333), ("2026-12-01", 3333)]
    assert [(s.instalment_number, s.invoice_id, s.kind, s.amount_cents)
            for s in verdict.slices] == [
        (1, 2, "late_fee", 500), (1, 1, "principal", 2834),
        (2, 1, "principal", 1166), (2, 2, "principal", 2167),
        (3, 2, "principal", 3333)]


def test_settlement_blockers() -> None:
    empty = plan_settlement((), count=2, first_due="2026-10-01",
                            as_of="2026-09-15")
    assert empty.blockers == ("no_arrears",)
    settled = plan_settlement((ArrearsItem(1, "2026-08-01", 0),), count=2,
                              first_due="2026-09-01", as_of="2026-09-15")
    assert settled.blockers == ("arrears_settled",
                                "first_due_before_as_of:2026-09-01<2026-09-15")


def test_settlement_input_refusals() -> None:
    with refusal_batch("settlement_input_refusals") as case:
        case('settlement_invoice',
             lambda: plan_settlement(
                 (ArrearsItem(1, '2026-08-01', 100), ArrearsItem(1, '2026-08-02', 100)),
                 count=1,
                 first_due='2026-10-01',
                 as_of='2026-09-15',
             ))
        case("settlement_late_fee", lambda: plan_settlement(
            (ArrearsItem(1, "2026-08-01", 100, 101),), count=1,
            first_due="2026-10-01", as_of="2026-09-15"))
        case('plan_count',
             lambda: plan_settlement(
                 ITEMS,
                 count=0,
                 first_due='2026-10-01',
                 as_of='2026-09-15',
             ))


def test_settlement_property_slices_sum_to_total() -> None:
    rng = random.Random(20261227)
    for _settlement_trial in range(60):
        items = tuple(ArrearsItem(n + 1, f"2026-0{n + 1}-01",
                                  rng.randint(1, 90000),
                                  rng.randint(0, 500))
                      for n in range(rng.randint(1, 5)))
        items = tuple(item._replace(
            late_fee_cents=min(item.late_fee_cents, item.balance_cents))
            for item in items)
        verdict = plan_settlement(items, count=rng.randint(1, 12),
                                  first_due="2026-10-01", as_of="2026-09-15")
        assert verdict.ok
        assert sum(i.amount_cents for i in verdict.instalments) == verdict.total_cents
        assert sum(s.amount_cents for s in verdict.slices) == verdict.total_cents


def test_domain_settlement_plan_over_live_arrears(repo, setup) -> None:
    from tests.factories import issued_invoice, settlement_for, team_payment

    older = issued_invoice(repo, setup, 4000, "2026-08-15")
    newer = issued_invoice(repo, setup, 6000, "2026-09-01")
    team_payment(repo, setup, 1000, invoice_id=int(newer["id"]))
    plan = settlement_for(repo, setup)
    assert (plan["party"], plan["total_cents"]) == ("Alpha", 9000)
    assert [row["invoice_id"] for row in plan["invoices"]] == [
        int(older["id"]), int(newer["id"])]
    assert [row["amount_cents"] for row in plan["instalments"]] == [3000] * 3
    assert plan["next_due_on"] == "2026-10-01"
    assert plan["catch_up_cents"] == 3000
    first_slices = plan["instalments"][0]["slices"]
    assert [(row["invoice_id"], row["amount_cents"]) for row in first_slices] == [
        (int(older["id"]), 3000)]


def test_domain_settlement_refuses_settled_party(repo, setup) -> None:
    from tests.factories import issued_invoice, refused, settlement_for

    issued_invoice(repo, setup, 4000, "2026-12-01")  # not yet overdue
    with refused("settlement_blocked", message="no_arrears"):
        settlement_for(repo, setup)
    with refused("settlement_party", InputError):
        settlement_for(repo, setup, player_id=1)
