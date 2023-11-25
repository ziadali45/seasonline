
from seasonline import domain_payments
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    fee_schedule,
    issued_invoice,
    late_fees,
    refused,
    team_fees,
    team_payment,
)


def test_fifo_allocation_across_invoices(repo: Repository, setup: dict) -> None:
    early = issued_invoice(repo, setup, 10000, "2026-08-15")
    late = issued_invoice(repo, setup, 5000, "2026-09-15")
    outcome = team_payment(repo, setup, 12000)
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


def test_overpayment_leaves_unallocated_balance(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 4000, "2026-08-15")
    outcome = team_payment(repo, setup, 6000)
    payment = outcome["payment"]
    assert payment["allocated_cents"] == 4000
    assert payment["unallocated_cents"] == 2000
    assert payment["status"] == "part-allocated"


def test_reverse_payment_restores_balances(repo: Repository, setup: dict) -> None:
    reversed_invoice = issued_invoice(repo, setup, 10000, "2026-08-15")
    outcome = team_payment(repo, setup, 10000, invoice_id=int(reversed_invoice["id"]), team_id=None)
    assert repo.get("invoice", int(reversed_invoice["id"]))["status"] == "paid"
    reversed_payment = domain_payments.reverse_payment(
        repo, int(outcome["payment"]["id"]), actor=ACTOR, at=AT,
        reason="cheque bounced", as_of="2026-08-20",
    )
    assert reversed_payment["status"] == "reversed"
    restored = repo.get("invoice", int(reversed_invoice["id"]))
    assert restored["balance_cents"] == 10000
    assert restored["status"] == "overdue"  # due 2026-08-15, as_of later


def test_void_invoice_with_payments_refused(repo: Repository, setup: dict) -> None:
    paid_invoice = issued_invoice(repo, setup, 10000, "2026-08-15")
    team_payment(repo, setup, 5000, invoice_id=int(paid_invoice["id"]),
                 team_id=None)
    with refused("invoice_has_payments"):
        domain_payments.void_invoice(
            repo, int(paid_invoice["id"]), actor=ACTOR, at=AT,
            reason="duplicate")


def test_credit_note_capped_at_balance(repo: Repository, setup: dict) -> None:
    credit_invoice = issued_invoice(repo, setup, 10000, "2026-08-15")
    with refused("credit_exceeds_balance"):
        domain_payments.issue_credit_note(
            repo, int(credit_invoice["id"]), amount_cents=10001,
            issued_on="2026-08-05", reason="goodwill", actor=ACTOR, at=AT,
        )
    note = domain_payments.issue_credit_note(
        repo, int(credit_invoice["id"]), amount_cents=2500,
        issued_on="2026-08-05", reason="early-bird discount", actor=ACTOR, at=AT,
    )
    assert note["status"] == "applied"
    updated = repo.get("invoice", int(credit_invoice["id"]))
    assert updated["balance_cents"] == 7500
    assert updated["status"] == "part-paid"


def test_late_fees_idempotent_per_month(repo: Repository, setup: dict) -> None:
    late_schedule = fee_schedule(repo, setup, amount_cents=20000,
                                 instalments=1)
    invoices = team_fees(repo, late_schedule)
    assert len(invoices) == 2
    created = late_fees(repo, "2026-09-01")
    assert len(created) == 2
    assert all(line["amount_cents"] == 1000 for line in created)  # 5% of 200.00
    again = late_fees(repo, "2026-09-20")
    assert again == []
    october = late_fees(repo, "2026-10-01")
    assert len(october) == 2
    assert all(line["amount_cents"] == 1050 for line in october)  # 5% of 210.00


def test_arrears_exact_days(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 10000, "2026-08-15")
    issued_invoice(repo, setup, 5000, "2026-09-15")
    rows = domain_payments.arrears(repo, as_of="2026-09-01")
    assert len(rows) == 1
    assert rows[0]["days_overdue"] == 17
    assert rows[0]["balance_cents"] == 10000
    assert rows[0]["team_name"] == "Alpha"


def test_team_statement_reconciles(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 10000, "2026-08-15")
    issued_invoice(repo, setup, 5000, "2026-09-15")
    team_payment(repo, setup, 12000)
    statement = domain_payments.team_statement(
        repo, int(setup["teams"][0]["id"]),
        season_id=int(setup["season"]["id"]), as_of="2026-09-20",
    )
    assert statement["team"] == "Alpha"
    assert statement["invoices"] == 2
    assert statement["billed_cents"] == 15000
    assert statement["paid_cents"] == 12000
    assert statement["balance_cents"] == 3000
    assert statement["overdue_cents"] == 3000
    assert statement["overdue_invoices"] == 1
    assert statement["unallocated_cents"] == 0


def test_named_invoice_allocation_skips_earlier(repo: Repository, setup: dict) -> None:
    early = issued_invoice(repo, setup, 10000, "2026-08-15")
    late = issued_invoice(repo, setup, 5000, "2026-09-15")
    outcome = team_payment(repo, setup, 5000, invoice_id=int(late["id"]),
                           team_id=None)
    assert [a["invoice_id"] for a in outcome["allocations"]] == [late["id"]]
    assert repo.get("invoice", int(late["id"]))["status"] == "paid"
    assert repo.get("invoice", int(early["id"]))["balance_cents"] == 10000
    # Party is derived from the named invoice.
    assert outcome["payment"]["team_id"] == setup["teams"][0]["id"]


def test_allocate_remaining_after_new_invoice(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 4000, "2026-08-15")
    outcome = team_payment(repo, setup, 9000)
    payment = outcome["payment"]
    assert payment["unallocated_cents"] == 5000
    second = issued_invoice(repo, setup, 6000, "2026-09-15")
    allocations = domain_payments.allocate_payment(
        repo, int(payment["id"]), actor=ACTOR, at=AT, as_of="2026-08-20"
    )
    assert [(a["invoice_id"], a["amount_cents"]) for a in allocations] == [
        (second["id"], 5000)
    ]
    refreshed = repo.get("payment", int(payment["id"]))
    assert refreshed["status"] == "allocated"
    assert refreshed["unallocated_cents"] == 0
    with refused("payment_fully_allocated"):
        domain_payments.allocate_payment(
            repo, int(payment["id"]), actor=ACTOR, at=AT, as_of="2026-08-21"
        )


def test_void_unpaid_invoice_and_payment_input_refusals(repo: Repository, setup: dict) -> None:
    invoice = issued_invoice(repo, setup, 7000, "2026-08-15")
    voided = domain_payments.void_invoice(
        repo, int(invoice["id"]), actor=ACTOR, at=AT, reason="issued in error"
    )
    assert voided["status"] == "void"
    with refused("invoice_closed"):
        domain_payments.void_invoice(
            repo, int(invoice["id"]), actor=ACTOR, at=AT, reason="again"
        )

    with refused("payment_amount", InputError):
        team_payment(repo, setup, 0)
    with refused("payment_party", InputError):
        team_payment(repo, setup, 100, team_id=None)
