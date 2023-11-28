"""Playoff roster lock: late registrations locked out, minimums named."""

from seasonline import playoff_eligibility
from seasonline.repository import Repository
from tests.factories import (
    make_bracket,
    make_player,
    played_division,
    register_for,
    register_pending,
    seed_bracket,
)


def _register(repo: Repository, name: str, team: dict,
              registered_on: str) -> None:
    register_for(repo, make_player(repo, name), team,
                 registered_on=registered_on)


def test_roster_lock_verdicts_per_team(repo: Repository) -> None:
    lock_setup = played_division(repo)
    alpha, beta = lock_setup["teams"][0], lock_setup["teams"][1]
    _register(repo, "Early Alpha", alpha, "2026-08-15")
    _register(repo, "Second Alpha", alpha, "2026-08-20")
    _register(repo, "Late Alpha", alpha, "2026-09-15")
    _register(repo, "Early Beta", beta, "2026-08-15")
    register_pending(repo, make_player(repo, "Pending Beta"), beta,
                     registered_on="2026-08-16")
    bracket = make_bracket(repo, lock_setup, name="Lock Cup")
    seed_bracket(repo, bracket)
    view = playoff_eligibility.bracket_eligibility(
        repo, int(bracket["id"]), lock_on="2026-09-01")
    by_team = {row["team"]: row for row in view["teams"]}
    assert by_team["Alpha"]["eligible_count"] == 2
    assert by_team["Alpha"]["locked_out_count"] == 1
    assert by_team["Alpha"]["meets_roster_min"] is True
    late = next(p for p in by_team["Alpha"]["players"]
                if p["player"] == "Late Alpha")
    assert (late["verdict"], late["reason"]) == (
        "locked_out", "registered_after_lock")
    assert by_team["Beta"]["eligible_count"] == 1
    assert by_team["Beta"]["ineligible_count"] == 1
    assert view["teams_below_roster_min"] == ["Beta", "Gamma", "Delta"]
    assert view["total_eligible"] == 3 and view["total_locked_out"] == 1


def test_eligibility_before_seeding_covers_division(repo: Repository) -> None:
    draft_setup = played_division(repo)
    draft = make_bracket(repo, draft_setup, name="Draft Cup", seeds=2)
    draft_view = playoff_eligibility.bracket_eligibility(
        repo, int(draft["id"]), lock_on="2026-09-01")
    assert [row["team"] for row in draft_view["teams"]] == [
        "Alpha", "Beta", "Delta", "Gamma"]
    assert draft_view["bracket_status"] == "draft"
