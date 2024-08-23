"""Season fees closeout and the unsettled-fees archive blocker."""

from datetime import date

from seasonline import season_lifecycle
from seasonline.repository import Repository
from tests.factories import (
    create_invoice,
    issued_invoice,
    league_setup,
    season_closeout,
    season_facts,
    team_payment,
)


def test_closeout_blockers_clear_when_paid(repo: Repository) -> None:
    close_setup = league_setup(repo)
    season_id = int(close_setup["season"]["id"])
    issued_invoice(repo, close_setup, 10000, "2026-09-01")
    outcome = season_closeout(repo, close_setup)
    assert outcome["open_balance_cents"] == 10000
    assert outcome["overdue_invoices"] == 1
    assert outcome["blockers"] == ["unsettled_fees_cents:10000"]
    assert outcome["fees_settled"] is False
    facts = season_facts(repo, season_id)
    dates = season_lifecycle.SeasonDates(
        starts_on=date(2026, 9, 5), ends_on=date(2027, 5, 29),
        registration_opens_on=date(2026, 7, 1),
        registration_closes_on=date(2026, 8, 31))
    archive_blockers = season_lifecycle.blockers_for(
        "archive", facts, dates, date(2026, 10, 1))
    assert "unsettled_fees_cents:10000" in archive_blockers
    team_payment(repo, close_setup, 10000)
    settled = season_closeout(repo, close_setup)
    assert settled["blockers"] == [] and settled["fees_settled"] is True
    assert settled["open_invoices"] == 0


def test_closeout_names_drafts_and_unallocated(repo: Repository) -> None:
    draft_setup = league_setup(repo)
    create_invoice(repo, draft_setup, description="Draft fee",
                   issued_on="2026-09-01",
                   team_id=int(draft_setup["teams"][0]["id"]))
    team_payment(repo, draft_setup, 2500)
    outcome = season_closeout(repo, draft_setup)
    assert outcome["draft_invoices"] == 1
    assert outcome["unallocated_payments_cents"] == 2500
    assert outcome["blockers"] == [
        "draft_invoices:1", "unallocated_payments_cents:2500"]


def test_closeout_reconciliation_identities_and_write_offs( repo: Repository) -> None:
    from tests.factories import write_off_decide, write_off_request

    recon_setup = league_setup(repo)
    invoice = issued_invoice(repo, recon_setup, 10000, "2026-09-01")
    team_payment(repo, recon_setup, 3000, invoice_id=int(invoice["id"]))
    applied = write_off_request(repo, invoice, amount_cents=2000)
    write_off_decide(repo, applied)
    pending_invoice = issued_invoice(repo, recon_setup, 5000, "2026-09-01")
    write_off_request(repo, pending_invoice, amount_cents=1500)
    outcome = season_closeout(repo, recon_setup)
    recon = outcome["reconciliation"]
    assert (recon["billed_cents"], recon["paid_cents"]) == (15000, 3000)
    assert (recon["credited_cents"], recon["balance_cents"]) == (2000, 10000)
    assert (recon["invoice_drift_cents"], recon["allocation_drift_cents"],
            recon["credit_drift_cents"]) == (0, 0, 0)
    assert recon["applied_write_off_cents"] == 2000
    assert (recon["pending_write_off_requests"],
            recon["pending_write_off_cents"]) == (1, 1500)
    assert "pending_write_off_cents:1500" in outcome["blockers"]
    assert outcome["fees_settled"] is False


def test_closeout_blockers_order_and_drift() -> None:
    from seasonline.fees_closeout import _closeout_blockers

    reconciliation = {
        "pending_write_off_requests": 1, "pending_write_off_cents": 500,
        "invoice_drift_cents": 0, "allocation_drift_cents": -25,
        "credit_drift_cents": 0}
    blockers = _closeout_blockers(
        1200, {"draft_invoices": 2, "unallocated_payments_cents": 300},
        reconciliation)
    assert blockers == [
        "unsettled_fees_cents:1200", "draft_invoices:2",
        "unallocated_payments_cents:300", "pending_write_off_cents:500",
        "allocation_drift_cents:-25"]
    settled = _closeout_blockers(
        0, {"draft_invoices": 0, "unallocated_payments_cents": 0},
        {**reconciliation, "pending_write_off_requests": 0,
         "allocation_drift_cents": 0})
    assert settled == []
