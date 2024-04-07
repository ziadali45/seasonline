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


def test_payer_concentration_exact_ranking() -> None:
    from seasonline.fees_reporting import PartyBalance, assess_payer_concentration

    concentration = assess_payer_concentration(top_n=2, parties=(
        PartyBalance("team:2", "Beta", 40000, 30000),
        PartyBalance("team:1", "Alpha", 90000, 60000),
        PartyBalance("player:9", "Alex", 10000, 10000),
        PartyBalance("team:3", "Gamma", 5000, 0)))
    assert [(line.party_key, line.share_basis_points,
             line.cumulative_basis_points)
            for line in concentration.concentration_lines] == [
                ("team:1", 6000, 6000), ("team:2", 3000, 9000),
                ("player:9", 1000, 10000)]
    assert concentration.payer_count == 3
    assert concentration.total_balance_cents == 100000
    assert concentration.top_share_basis_points == 9000
    assert concentration.herfindahl_basis_points == 4600
    assert concentration.blockers == ("payer_concentration_high",)


def test_payer_concentration_refusals_and_property() -> None:
    from seasonline.fees_reporting import PartyBalance, assess_payer_concentration

    concentration_cases = (
        ("concentration_top_n", lambda: assess_payer_concentration(
            parties=(), top_n=0)),
        ("concentration_threshold", lambda: assess_payer_concentration(
            parties=(), concentration_threshold_basis_points=10001)),
        ("concentration_billed", lambda: assess_payer_concentration(
            parties=(PartyBalance("team:1", "Alpha", -1, 0),))),
        ("concentration_balance", lambda: assess_payer_concentration(
            parties=(PartyBalance("team:1", "Alpha", 100, -1),))),
    )
    assert_refusals(concentration_cases, InputError)
    concentration_rng = random.Random(20270101)
    for _concentration_trial in range(150):
        rows = tuple(PartyBalance(
            f"team:{index + 1}", f"Team {index + 1}",
            balance := concentration_rng.randint(0, 50000), balance)
            for index in range(concentration_rng.randint(0, 10)))
        judged = assess_payer_concentration(parties=rows, top_n=3)
        shares = [line.share_basis_points
                   for line in judged.concentration_lines]
        assert shares == sorted(shares, reverse=True)
        assert judged.top_share_basis_points == sum(shares[:3])
        assert 0 <= judged.herfindahl_basis_points <= 10000


def test_season_payer_concentration_domain(repo, setup) -> None:
    from seasonline.fees_reporting import season_payer_concentration
    from tests.factories import issued_invoice

    issued_invoice(repo, setup, 12000, "2026-09-01")
    board = season_payer_concentration(
        repo, int(setup["season"]["id"]), as_of="2026-09-20")
    assert board["payer_count"] == 1
    assert board["total_balance_cents"] == 12000
    assert board["top_share_basis_points"] == 10000
    assert board["parties"][0]["party"] == "Alpha"
    early_board = season_payer_concentration(
        repo, int(setup["season"]["id"]), as_of="2026-07-01")
    assert early_board["payer_count"] == 0
    assert early_board["blockers"] == []
