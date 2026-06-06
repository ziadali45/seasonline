"""Withdrawal refunds: unused fraction, credit leg, deadline refusal."""

from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    issue_credit_note,
    issued_invoice,
    league_setup,
    refused,
    team_payment,
    withdrawal_refund,
)


def test_refund_splits_cash_and_balance(repo: Repository) -> None:
    refund_setup = league_setup(repo)
    refund_invoice = issued_invoice(repo, refund_setup, 10001, "2026-09-01")
    team_payment(repo, refund_setup, 6000,
                 invoice_id=int(refund_invoice["id"]))
    outcome = withdrawal_refund(repo, refund_invoice, admin_fee_cents=100)
    assert outcome["gross_refund_cents"] == 3338
    assert outcome["refund_cents"] == 3238
    assert outcome["credit_cents"] == 2226
    assert outcome["elapsed_days"] == 118 and outcome["unused_days"] == 148
    settled = outcome["invoice"]
    assert settled["balance_cents"] == 1775
    assert settled["credited_cents"] == 2226
    assert outcome["refund_payment"]["status"] == "refunded"
    assert outcome["refund_payment"]["unallocated_cents"] == 0
    assert outcome["credit_note"]["status"] == "applied"


def test_refund_after_deadline_refuses(repo: Repository) -> None:
    late_setup = league_setup(repo)
    late_invoice = issued_invoice(repo, late_setup, 5000, "2026-09-01")
    team_payment(repo, late_setup, 5000, invoice_id=int(late_invoice["id"]))
    with refused("refund_deadline"):
        withdrawal_refund(repo, late_invoice, withdrawn_on="2027-02-02")
    assert repo.count("credit-note") == 0
    assert repo.count("payment") == 1


def test_refund_admin_fee_above_gross_refuses(repo: Repository) -> None:
    admin_setup = league_setup(repo)
    admin_invoice = issued_invoice(repo, admin_setup, 5000, "2026-09-01")
    team_payment(repo, admin_setup, 1000, invoice_id=int(admin_invoice["id"]))
    with refused("refund_negative", InputError):
        withdrawal_refund(repo, admin_invoice, admin_fee_cents=99999)


def test_refund_withdrawal_is_not_repeatable(repo: Repository) -> None:
    setup = league_setup(repo)
    invoice = issued_invoice(repo, setup, 10001, "2026-09-01")
    team_payment(repo, setup, 6000, invoice_id=int(invoice["id"]))
    withdrawal_refund(repo, invoice, admin_fee_cents=100)
    with refused("refund_already"):
        withdrawal_refund(repo, invoice, admin_fee_cents=100)
    assert repo.count("payment") == 2


def test_refund_reverses_unused_credited_leg(repo: Repository) -> None:
    setup = league_setup(repo)
    invoice = issued_invoice(repo, setup, 10001, "2026-09-01")
    issue_credit_note(repo, invoice, amount_cents=4000,
                      issued_on="2026-09-01", reason="goodwill")
    team_payment(repo, setup, 6001, invoice_id=int(invoice["id"]))
    outcome = withdrawal_refund(repo, invoice)
    # Unused fraction 148/266 of the 4000 credit is withdrawn; the
    # invoice balance left is that reversed credit, nothing else.
    assert outcome["credited_reversed_cents"] == 2226
    assert outcome["invoice"]["credited_cents"] == 1774
    assert outcome["invoice"]["balance_cents"] == 2226
