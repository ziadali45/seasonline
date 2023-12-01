"""Mid-season join proration: exact cents, refusals, issued invoice."""

from seasonline import fees_joining
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import fee_schedule, league_setup, prorated_join, refused

SEASON = {"season_starts_on": "2026-09-05", "season_ends_on": "2027-05-29"}


def test_prorated_fee_exact_cents() -> None:
    midway = fees_joining.prorated_fee(10001, joined_on="2027-01-01", **SEASON)
    assert midway["total_days"] == 267
    assert midway["elapsed_days"] == 118 and midway["remaining_days"] == 149
    assert midway["due_cents"] + midway["elapsed_cents"] == 10001
    assert midway["due_cents"] == 5581 and midway["full_fee"] is False
    opening = fees_joining.prorated_fee(10001, joined_on="2026-08-15", **SEASON)
    assert opening["due_cents"] == 10001 and opening["full_fee"] is True
    last_day = fees_joining.prorated_fee(10001, joined_on="2027-05-29", **SEASON)
    assert last_day["remaining_days"] == 1 and last_day["due_cents"] == 37
    with refused("join_after_season"):
        fees_joining.prorated_fee(10001, joined_on="2027-05-30", **SEASON)
    with refused("proration_amount", InputError):
        fees_joining.prorated_fee(-1, joined_on="2026-09-05", **SEASON)


def test_prorate_join_fee_issues_invoice(repo: Repository) -> None:
    join_setup = league_setup(repo)
    join_schedule = fee_schedule(repo, join_setup)
    alpha_id = int(join_setup["teams"][0]["id"])
    outcome = prorated_join(repo, join_schedule, team_id=alpha_id)
    invoice = outcome["invoice"]
    assert invoice["total_cents"] == 5581
    assert sum(outcome["instalments_cents"]) == 5581
    assert len(outcome["instalments_cents"]) == 3
    with refused("proration_already_invoiced"):
        prorated_join(repo, join_schedule, issued_on="2027-01-03",
                      team_id=alpha_id)
    with refused("proration_party", InputError):
        prorated_join(repo, join_schedule, issued_on="2027-01-03",
                      player_id=1)
