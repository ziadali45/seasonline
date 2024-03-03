"""Round-4 closeout end to end: honours, settlement, write-off, refund.

One season carries both depth programmes to their stored outcomes and
the closeout reconciliation must still name every cent exactly.
"""

from seasonline.repository import Repository
from tests.factories import (
    advance_season,
    bracket_rows,
    ceremony_record,
    complete_playoff,
    honours_roll,
    issued_invoice,
    party_refund,
    season_closeout,
    settlement_for,
    slot_winner,
    team_payment,
    write_off_decide,
    write_off_request,
)


def test_season_closeout_honours_and_fees(repo: Repository) -> None:
    setup, bracket = complete_playoff(
        repo, name="Closeout Cup", third_place=True)
    closeout_bronze = bracket_rows(repo, bracket, round_name="third-place")[0]
    slot_winner(repo, closeout_bronze, setup["teams"][2])
    advance_season(repo, setup, "2026-10-14")
    ceremony = ceremony_record(repo, bracket, held_on="2026-10-20",
                               notes="Presentation night")
    assert ceremony["ceremony"]["status"] == "held"
    closeout_roll = honours_roll(repo, setup)
    assert [(row["place"], row["team"]) for row in closeout_roll["rows"]] == [
        (1, "Alpha"), (2, "Beta"), (3, "Gamma")]
    assert (closeout_roll["awards_allocated"], closeout_roll["complete"]) == (3, True)

    settled_invoice = issued_invoice(repo, setup, 10000, "2026-09-01")
    team_payment(repo, setup, 12000, invoice_id=int(settled_invoice["id"]))
    arrears_invoice = issued_invoice(repo, setup, 6000, "2026-09-01")
    closeout_plan = settlement_for(repo, setup)
    assert (closeout_plan["total_cents"], closeout_plan["catch_up_cents"]) == (6000, 2000)
    assert [row["amount_cents"] for row in closeout_plan["instalments"]] == [2000] * 3

    request = write_off_request(repo, arrears_invoice, amount_cents=2000)
    decided = write_off_decide(repo, request, notes="hardship agreed")
    assert decided["remaining_cents"] == 4000
    refund = party_refund(repo, setup, 1500)
    assert [(s["kind"], s["amount_cents"]) for s in refund["slices"]] == [
        ("unallocated", 1500)]

    outcome = season_closeout(repo, setup, as_of="2026-10-31")
    closeout_recon = outcome["reconciliation"]
    assert (closeout_recon["billed_cents"], closeout_recon["paid_cents"],
            closeout_recon["credited_cents"], closeout_recon["balance_cents"]) == (
        16000, 10000, 2000, 4000)
    assert (closeout_recon["invoice_drift_cents"], closeout_recon["allocation_drift_cents"],
            closeout_recon["credit_drift_cents"]) == (0, 0, 0)
    assert closeout_recon["applied_write_off_cents"] == 2000
    assert outcome["unallocated_payments_cents"] == 500
    assert outcome["blockers"] == [
        "unsettled_fees_cents:4000", "unallocated_payments_cents:500"]
    assert outcome["fees_settled"] is False  # balance remains open
