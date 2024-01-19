"""Worked examples from docs/operations.md, verified end to end.

The numbers asserted here are the numbers the operations guide
quotes, so the documentation cannot drift from the behaviour.
"""

from seasonline import fees_ageing, fees_escalation, fees_rollup
from seasonline.repository import Repository
from tests.factories import (
    advance_season,
    bracket_rows,
    bracket_summary,
    champion_award,
    fee_schedule,
    issued_invoice,
    league_setup,
    make_bracket,
    played_division,
    prorated_join,
    record_tie,
    season_closeout,
    seed_bracket,
    slot_winner,
    team_payment,
    tiered_late_fees,
    withdrawal_refund,
)


def test_playoff_worked_example(repo: Repository) -> None:
    example_setup = played_division(repo)
    example_bracket = make_bracket(repo, example_setup, seeds=3, legs=2,
                           away_goals=True,
                           name="Example Cup")
    seed_bracket(repo, example_bracket)
    example_opening = bracket_summary(repo, example_bracket)
    assert example_opening["alive"] == ["Alpha", "Beta", "Gamma"]
    assert example_opening["rounds"][0]["byes"] == 1
    semis = [row for row in bracket_rows(repo, example_bracket)
             if row["round_name"] == "semi-final"]
    live_semi = next(row for row in semis if row["status"] == "seeded")
    tie = record_tie(repo, live_semi, first_home_goals=2,
                     first_away_goals=1, second_home_goals=0,
                     second_away_goals=1)
    assert tie["decided_by"] == "away_goals"
    assert tie["aggregate_home_goals"] == 2
    assert tie["aggregate_away_goals"] == 2
    final = tie["advanced_to"]
    slot_winner(repo, final, example_setup["teams"][0])
    example_done = bracket_summary(repo, example_bracket)
    assert example_done["champion"] == "Alpha"
    advance_season(repo, example_setup, "2026-10-15")
    award = champion_award(repo, example_bracket)
    assert award["champion"] == "Alpha"
    assert advance_season(repo, example_setup, "2026-10-22")["phase"] == "awards"


def test_fees_worked_example(repo: Repository) -> None:
    fees_setup = league_setup(repo)
    schedule = fee_schedule(repo, fees_setup)
    joined = prorated_join(repo, schedule,
                           team_id=int(fees_setup["teams"][0]["id"]))
    assert joined["invoice"]["total_cents"] == 5581
    assert joined["proration"]["elapsed_cents"] == 4420
    invoice = issued_invoice(repo, fees_setup, 10001, "2026-09-01",
                             team_id=int(fees_setup["teams"][1]["id"]),
                             description="Example fee")
    team_payment(repo, fees_setup, 6000, invoice_id=int(invoice["id"]),
                 team_id=int(fees_setup["teams"][1]["id"]))
    refund = withdrawal_refund(repo, invoice, admin_fee_cents=100)
    assert refund["refund_cents"] == 3238
    assert refund["credit_cents"] == 2226
    escalation = fees_escalation.escalation_report(repo, as_of="2027-01-01")
    assert escalation["summary"]["suspension-referral"]["invoices"] >= 1
    example_charged = tiered_late_fees(repo, "2027-01-01")
    assert example_charged
    assert all(row["amount_cents"] > 0 for row in example_charged)
    ageing = fees_ageing.fees_ageing(repo, as_of="2027-01-01")
    assert ageing["open_balance_cents"] > 0
    rollup = fees_rollup.season_fee_rollup(
        repo, season_id=int(fees_setup["season"]["id"]), as_of="2027-01-01")
    assert rollup["season_totals"]["billed_cents"] >= 15582
    closeout = season_closeout(repo, fees_setup, as_of="2027-01-01")
    assert closeout["fees_settled"] is False
    assert closeout["blockers"]
