"""Allocation waterfall preview: late fees first, principal oldest."""

from seasonline import domain_fees, fees_waterfall
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, issued_invoice, league_setup, refused


def test_waterfall_pays_late_fees_first(repo: Repository) -> None:
    fall_setup = league_setup(repo)
    older = issued_invoice(repo, fall_setup, 5000, "2026-09-01")
    newer = issued_invoice(repo, fall_setup, 8000, "2026-10-01")
    domain_fees.add_invoice_line(
        repo, int(newer["id"]), description="Late fee 2026-11", quantity=1,
        unit_cents=400, actor=ACTOR, at=AT)
    outcome = fees_waterfall.payment_waterfall(
        repo, amount_cents=6000, team_id=int(fall_setup["teams"][0]["id"]))
    allocations = [(row["invoice_id"], row["kind"], row["amount_cents"])
                   for row in outcome["allocations"]]
    assert allocations == [(newer["id"], "late_fee", 400),
                           (older["id"], "principal", 5000),
                           (newer["id"], "principal", 600)]
    assert outcome["unallocated_cents"] == 0
    assert outcome["open_balance_cents"] == 13400


def test_waterfall_overpayment_unallocated(repo: Repository) -> None:
    over_setup = league_setup(repo)
    issued_invoice(repo, over_setup, 3000, "2026-09-01")
    outcome = fees_waterfall.payment_waterfall(
        repo, amount_cents=5000, team_id=int(over_setup["teams"][0]["id"]))
    assert outcome["unallocated_cents"] == 2000
    with refused("waterfall_party", InputError):
        fees_waterfall.payment_waterfall(repo, amount_cents=100)
