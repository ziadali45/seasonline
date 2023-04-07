import pytest

from seasonline import domain_fees, domain_payments
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup


def _issued(repo: Repository, setup: dict, amount: int, due: str) -> dict:
    invoice = domain_fees.create_invoice(
        repo, season_id=int(setup["season"]["id"]),
        team_id=int(setup["teams"][0]["id"]), issued_on="2026-08-01",
        due_on=due, description=f"Invoice {amount}", actor=ACTOR, at=AT,
    )
    domain_fees.add_invoice_line(
        repo, int(invoice["id"]), description="Fee", quantity=1,
        unit_cents=amount, actor=ACTOR, at=AT,
    )
    return domain_fees.issue_invoice(
        repo, int(invoice["id"]), actor=ACTOR, at=AT, as_of="2026-08-01"
    )


def test_fifo_allocation_across_invoices(repo: Repository) -> None:
    setup = league_setup(repo)
    early = _issued(repo, setup, 10000, "2026-08-15")
    late = _issued(repo, setup, 5000, "2026-09-15")
    outcome = domain_payments.record_payment(
        repo, received_on="2026-08-10", amount_cents=12000,
        team_id=int(setup["teams"][0]["id"]), actor=ACTOR, at=AT,
    )
    allocations = outcome["allocations"]
    assert [(a["invoice_id"], a["amount_cents"]) for a in allocations] == [
        (early["id"], 10000), (late["id"], 2000),
    ]
    assert repo.get("invoice", int(early["id"]))["status"] == "paid"
    part = repo.get("invoice", int(late["id"]))
    assert part["status"] == "part-paid" and part["balance_cents"] == 3000
    payment = outcome["payment"]
    assert payment["status"] == "allocated"
    assert payment["unallocated_cents"] == 0


def test_overpayment_leaves_unallocated_balance(repo: Repository) -> None:
    setup = league_setup(repo)
    _issued(repo, setup, 4000, "2026-08-15")
    outcome = domain_payments.record_payment(
        repo, received_on="2026-08-10", amount_cents=6000,
        team_id=int(setup["teams"][0]["id"]), actor=ACTOR, at=AT,
    )
    payment = outcome["payment"]
    assert payment["allocated_cents"] == 4000
    assert payment["unallocated_cents"] == 2000
    assert payment["status"] == "part-allocated"


def test_reverse_payment_restores_balances(repo: Repository) -> None:
    setup = league_setup(repo)
    invoice = _issued(repo, setup, 10000, "2026-08-15")
    outcome = domain_payments.record_payment(
        repo, received_on="2026-08-10", amount_cents=10000,
        invoice_id=int(invoice["id"]), actor=ACTOR, at=AT,
    )
    assert repo.get("invoice", int(invoice["id"]))["status"] == "paid"
    reversed_payment = domain_payments.reverse_payment(
        repo, int(outcome["payment"]["id"]), actor=ACTOR, at=AT,
        reason="cheque bounced", as_of="2026-08-20",
    )
    assert reversed_payment["status"] == "reversed"
    restored = repo.get("invoice", int(invoice["id"]))
    assert restored["balance_cents"] == 10000
    assert restored["status"] == "overdue"  # due 2026-08-15, as_of later


def test_void_invoice_with_payments_refused(repo: Repository) -> None:
    setup = league_setup(repo)
    invoice = _issued(repo, setup, 10000, "2026-08-15")
    domain_payments.record_payment(
        repo, received_on="2026-08-10", amount_cents=5000,
        invoice_id=int(invoice["id"]), actor=ACTOR, at=AT,
    )
    with pytest.raises(RefusalError) as caught:
        domain_payments.void_invoice(
            repo, int(invoice["id"]), actor=ACTOR, at=AT, reason="duplicate"
        )
    assert caught.value.code == "invoice_has_payments"
