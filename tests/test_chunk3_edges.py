"""Edge cases across the round-3 playoff and fees depth."""

from seasonline import (
    domain_payments,
    fees_ageing,
    fees_plans,
    fees_waterfall,
    playoff_bracket,
)
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    bracket_summary,
    complete_playoff,
    issued_invoice,
    league_setup,
    make_player,
    refused,
    season_closeout,
    team_payment,
)


def test_bracket_field_plan_edges() -> None:
    assert playoff_bracket.bye_seeds(2) == ()
    assert playoff_bracket.bye_seeds(5) == (1, 2, 3)
    assert playoff_bracket.field_plan(64).bracket_size == 64
    assert playoff_bracket.chalk_path(1, 6)[-1] == ("final", 2)
    with refused("bracket_entrants", InputError):
        playoff_bracket.field_plan(65)
    with refused("bracket_entrants", InputError):
        playoff_bracket.field_plan(1)


def test_third_place_winner_does_not_crown(repo: Repository) -> None:
    _setup, bracket = complete_playoff(repo, name="Consolation Cup",
                                       third_place=True)
    summary = bracket_summary(repo, bracket)
    assert summary["champion"] == "Alpha"
    assert summary["third_place"] is None
    assert summary["slots_total"] == 4


def test_weekly_plan_status(repo: Repository) -> None:
    weekly_setup = league_setup(repo)
    weekly_invoice = issued_invoice(repo, weekly_setup, 3000, "2026-09-01")
    team_payment(repo, weekly_setup, 1000,
                 invoice_id=int(weekly_invoice["id"]))
    status = fees_plans.plan_status(
        repo, int(weekly_invoice["id"]), count=3, first_due="2026-09-01",
        as_of="2026-09-09", cadence="weekly")
    assert [row["due_on"] for row in status["instalments"]] == [
        "2026-09-01", "2026-09-08", "2026-09-15"]
    assert status["missed_count"] == 1
    assert status["catch_up_cents"] == 1000


def test_player_waterfall_and_ageing_season_filter(
        repo: Repository) -> None:
    edge_setup = league_setup(repo)
    edge_player = make_player(repo, "Edge Player")
    issued_invoice(repo, edge_setup, 4500, "2026-09-01", team_id=None,
                   player_id=int(edge_player["id"]),
                   description="Edge player fee")
    fall = fees_waterfall.payment_waterfall(
        repo, amount_cents=2000, player_id=int(edge_player["id"]))
    assert fall["allocations"][0]["amount_cents"] == 2000
    assert fall["allocations"][0]["remaining_cents"] == 2500
    ageing = fees_ageing.fees_ageing(
        repo, as_of="2027-01-01",
        season_id=int(edge_setup["season"]["id"]))
    assert ageing["open_balance_cents"] == 4500


def test_closeout_void_invoice_settles(repo: Repository) -> None:
    writeoff_setup = league_setup(repo)
    writeoff_invoice = issued_invoice(repo, writeoff_setup, 7000,
                                      "2026-09-01")
    domain_payments.void_invoice(
        repo, int(writeoff_invoice["id"]), actor=ACTOR, at=AT,
        reason="duplicate")
    outcome = season_closeout(repo, writeoff_setup)
    assert outcome["open_invoices"] == 0
    assert outcome["fees_settled"] is True
