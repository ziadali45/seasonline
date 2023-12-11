"""Season fees closeout and the unsettled-fees archive blocker."""

from datetime import date

from seasonline import domain_fees, domain_season, season_lifecycle
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    issued_invoice,
    league_setup,
    season_closeout,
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
    facts = domain_season.season_facts(repo, season_id)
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
    season_id = int(draft_setup["season"]["id"])
    domain_fees.create_invoice(
        repo, season_id=season_id, issued_on="2026-09-01",
        description="Draft fee", actor=ACTOR, at=AT,
        team_id=int(draft_setup["teams"][0]["id"]))
    team_payment(repo, draft_setup, 2500)
    outcome = season_closeout(repo, draft_setup)
    assert outcome["draft_invoices"] == 1
    assert outcome["unallocated_payments_cents"] == 2500
    assert outcome["blockers"] == [
        "draft_invoices:1", "unallocated_payments_cents:2500"]
