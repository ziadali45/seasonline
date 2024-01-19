"""Tiered late fees: stage rate on principal, idempotent per month."""

from seasonline.repository import Repository
from tests.factories import issued_invoice, league_setup, tiered_late_fees


def test_tiered_fees_by_stage_and_idempotent(repo: Repository) -> None:
    tiered_setup = league_setup(repo)
    suspended = issued_invoice(repo, tiered_setup, 10000, "2026-10-20")
    warned = issued_invoice(repo, tiered_setup, 8000, "2026-12-10")
    reminded = issued_invoice(repo, tiered_setup, 5000, "2026-12-28")
    charged = tiered_late_fees(repo, "2027-01-01")
    amounts = {row["invoice_id"]: row["amount_cents"] for row in charged}
    assert amounts == {suspended["id"]: 1000, warned["id"]: 200}
    assert tiered_late_fees(repo, "2027-01-02") == []
    february = tiered_late_fees(repo, "2027-02-01")
    feb_amounts = {row["invoice_id"]: row["amount_cents"]
                   for row in february}
    # Principal only: suspended fee is 10% of 10000 again, not of 11000;
    # warned has escalated to final-notice at 5% of 8000.
    assert feb_amounts[suspended["id"]] == 1000
    assert feb_amounts[warned["id"]] == 400
    assert reminded["id"] in feb_amounts  # now warning stage


def test_tiered_fees_skip_current_invoices(repo: Repository) -> None:
    current_setup = league_setup(repo)
    issued_invoice(repo, current_setup, 9000, "2027-02-01")
    assert tiered_late_fees(repo, "2027-01-01") == []
