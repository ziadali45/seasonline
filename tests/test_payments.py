
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    allocate_payment,
    arrears,
    fee_schedule,
    issue_credit_note,
    issued_invoice,
    late_fees,
    refused,
    reverse_payment,
    stored_row,
    team_fees,
    team_payment,
    team_statement,
    void_invoice,
)


def test_fifo_allocation_across_invoices(repo: Repository, setup: dict) -> None:
    test_early = issued_invoice(repo, setup, 10000, "2026-08-15")
    test_late = issued_invoice(repo, setup, 5000, "2026-09-15")
    test_outcome = team_payment(repo, setup, 12000)
    test_allocations = test_outcome["allocations"]
    assert [(a["invoice_id"], a["amount_cents"]) for a in test_allocations] == [
        (test_early["id"], 10000), (test_late["id"], 2000),
    ]
    assert stored_row(repo, "invoice", test_early)["status"] == "paid"
    test_part = stored_row(repo, "invoice", test_late)
    assert test_part["status"] == "part-paid" and test_part["balance_cents"] == 3000
    test_fifo_payment = test_outcome["payment"]
    assert test_fifo_payment["status"] == "allocated"
    assert test_fifo_payment["unallocated_cents"] == 0


def test_overpayment_leaves_unallocated_balance(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 4000, "2026-08-15")
    test_outcome = team_payment(repo, setup, 6000)
    test_overpaid_payment = test_outcome["payment"]
    assert test_overpaid_payment["allocated_cents"] == 4000
    assert test_overpaid_payment["unallocated_cents"] == 2000
    assert test_overpaid_payment["status"] == "part-allocated"


def test_reverse_payment_restores_balances(repo: Repository, setup: dict) -> None:
    reversed_invoice = issued_invoice(repo, setup, 10000, "2026-08-15")
    outcome = team_payment(repo, setup, 10000, invoice_id=int(reversed_invoice["id"]), team_id=None)
    assert stored_row(repo, "invoice", reversed_invoice)["status"] == "paid"
    test_reversed_payment = reverse_payment(
        repo, outcome["payment"], reason="cheque bounced",
        as_of="2026-08-20")
    assert test_reversed_payment["status"] == "reversed"
    test_restored = stored_row(repo, "invoice", reversed_invoice)
    assert test_restored["balance_cents"] == 10000
    assert test_restored["status"] == "overdue"  # due 2026-08-15, as_of later


def test_void_invoice_with_payments_refused(repo: Repository, setup: dict) -> None:
    test_paid_invoice = issued_invoice(repo, setup, 10000, "2026-08-15")
    team_payment(repo, setup, 5000, invoice_id=int(test_paid_invoice["id"]),
                 team_id=None)
    with refused("invoice_has_payments"):
        void_invoice(repo, test_paid_invoice, "duplicate")


def test_credit_note_capped_at_balance(repo: Repository, setup: dict) -> None:
    test_credit_invoice = issued_invoice(repo, setup, 10000, "2026-08-15")
    with refused("credit_exceeds_balance"):
        issue_credit_note(repo, test_credit_invoice, amount_cents=10001,
                          issued_on="2026-08-05", reason="goodwill")
    test_note = issue_credit_note(repo, test_credit_invoice, amount_cents=2500,
                             issued_on="2026-08-05",
                             reason="early-bird discount")
    assert test_note["status"] == "applied"
    test_updated = stored_row(repo, "invoice", test_credit_invoice)
    assert test_updated["balance_cents"] == 7500
    assert test_updated["status"] == "part-paid"


def test_late_fees_idempotent_per_month(repo: Repository, setup: dict) -> None:
    test_late_schedule = fee_schedule(repo, setup, amount_cents=20000,
                                 instalments=1)
    test_invoices = team_fees(repo, test_late_schedule)
    assert len(test_invoices) == 2
    test_created = late_fees(repo, "2026-09-01")
    assert len(test_created) == 2
    assert all(test_line["amount_cents"] == 1000 for test_line in test_created)  # 5% of 200.00
    test_again = late_fees(repo, "2026-09-20")
    assert test_again == []
    test_october = late_fees(repo, "2026-10-01")
    assert len(test_october) == 2
    assert all(test_line["amount_cents"] == 1050 for test_line in test_october)  # 5% of 210.00


def test_arrears_exact_days(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 10000, "2026-08-15")
    issued_invoice(repo, setup, 5000, "2026-09-15")
    test_rows = arrears(repo, "2026-09-01")
    assert len(test_rows) == 1
    assert test_rows[0]["days_overdue"] == 17
    assert test_rows[0]["balance_cents"] == 10000
    assert test_rows[0]["team_name"] == "Alpha"


def test_team_statement_reconciles(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 10000, "2026-08-15")
    issued_invoice(repo, setup, 5000, "2026-09-15")
    team_payment(repo, setup, 12000)
    test_statement = team_statement(repo, setup)
    assert test_statement["team"] == "Alpha"
    assert test_statement["invoices"] == 2
    assert test_statement["billed_cents"] == 15000
    assert test_statement["paid_cents"] == 12000
    assert test_statement["balance_cents"] == 3000
    assert test_statement["overdue_cents"] == 3000
    assert test_statement["overdue_invoices"] == 1
    assert test_statement["unallocated_cents"] == 0


def test_named_invoice_allocation_skips_earlier(repo: Repository, setup: dict) -> None:
    test_early = issued_invoice(repo, setup, 10000, "2026-08-15")
    test_late = issued_invoice(repo, setup, 5000, "2026-09-15")
    test_outcome = team_payment(repo, setup, 5000, invoice_id=int(test_late["id"]),
                           team_id=None)
    assert [a["invoice_id"] for a in test_outcome["allocations"]] == [test_late["id"]]
    assert stored_row(repo, "invoice", test_late)["status"] == "paid"
    assert stored_row(repo, "invoice", test_early)["balance_cents"] == 10000
    # Party is derived from the named invoice.
    assert test_outcome["payment"]["team_id"] == setup["teams"][0]["id"]


def test_allocate_remaining_after_new_invoice(repo: Repository, setup: dict) -> None:
    issued_invoice(repo, setup, 4000, "2026-08-15")
    test_outcome = team_payment(repo, setup, 9000)
    test_remaining_payment = test_outcome["payment"]
    assert test_remaining_payment["unallocated_cents"] == 5000
    test_second = issued_invoice(repo, setup, 6000, "2026-09-15")
    test_allocations = allocate_payment(repo, test_remaining_payment, "2026-08-20")
    assert [(a["invoice_id"], a["amount_cents"]) for a in test_allocations] == [
        (test_second["id"], 5000)
    ]
    test_refreshed = stored_row(repo, "payment", test_remaining_payment)
    assert test_refreshed["status"] == "allocated"
    assert test_refreshed["unallocated_cents"] == 0
    with refused("payment_fully_allocated"):
        allocate_payment(repo, test_remaining_payment, "2026-08-21")


def test_void_unpaid_invoice_and_payment_input_refusals(repo: Repository, setup: dict) -> None:
    test_invoice = issued_invoice(repo, setup, 7000, "2026-08-15")
    test_voided = void_invoice(repo, test_invoice, "issued in error")
    assert test_voided["status"] == "void"
    with refused("invoice_closed"):
        void_invoice(repo, test_invoice, "again")

    with refused("payment_amount", InputError):
        team_payment(repo, setup, 0)
    with refused("payment_party", InputError):
        team_payment(repo, setup, 100, team_id=None)


def test_payment_party_mismatch_refused(repo: Repository, setup: dict) -> None:
    invoice = issued_invoice(repo, setup, 5000, "2026-08-15")
    other_team = int(setup["teams"][1]["id"])
    with refused("payment_party_mismatch"):
        team_payment(repo, setup, 5000, team_id=other_team,
                     invoice_id=int(invoice["id"]))
    assert stored_row(repo, "invoice", invoice)["balance_cents"] == 5000


def test_payment_both_parties_refused(repo: Repository, setup: dict) -> None:
    from tests.factories import make_player

    player = make_player(repo, "Both Parties")
    with refused("payment_party", InputError):
        team_payment(repo, setup, 1000, player_id=int(player["id"]))
    assert repo.count("payment") == 0


def test_sponsor_overpayment_never_allocates_across_parties(
        repo: Repository, setup: dict) -> None:
    from tests.factories import ACTOR, AT

    sponsor = repo.create("sponsor", {"name": "Acme"}, actor=ACTOR, at=AT,
                          status="active")
    sponsor_invoice = issued_invoice(repo, setup, 3000, "2026-08-15",
                                     team_id=None, sponsor_id=int(sponsor["id"]))
    team_invoice = issued_invoice(repo, setup, 9000, "2026-08-20")
    outcome = team_payment(repo, setup, 8000, team_id=None,
                           invoice_id=int(sponsor_invoice["id"]))
    payment = outcome["payment"]
    assert payment["unallocated_cents"] == 5000
    with refused("payment_party", InputError):
        allocate_payment(repo, payment, as_of="2026-08-21")
    assert stored_row(repo, "invoice", team_invoice)["balance_cents"] == 9000


def test_refunded_money_cannot_be_reallocated(repo: Repository, setup: dict) -> None:
    from tests.factories import party_refund

    invoice = issued_invoice(repo, setup, 4000, "2026-08-15")
    outcome = team_payment(repo, setup, 5500, invoice_id=int(invoice["id"]))
    payment = outcome["payment"]
    party_refund(repo, setup, 2500)
    later = issued_invoice(repo, setup, 9000, "2026-09-15")
    with refused("payment_fully_allocated"):
        allocate_payment(repo, payment, as_of="2026-09-16")
    assert stored_row(repo, "invoice", later)["balance_cents"] == 9000
    assert stored_row(repo, "invoice", invoice)["paid_cents"] == 3000
