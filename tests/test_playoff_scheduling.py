"""Bracket slot scheduling: fixtures, return legs, official conflicts."""

from seasonline import playoff_scheduling
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    make_bracket,
    make_official,
    refused,
    seed_bracket,
    seeded_playoff,
)


def _schedule(repo: Repository, slot: dict, **overrides: object) -> dict:
    args: dict = {"scheduled_on": "2026-10-10", "kickoff_at": "15:00",
                  "actor": ACTOR, "at": AT}
    return playoff_scheduling.schedule_slot(
        repo, int(slot["id"]), **{**args, **overrides})


def test_schedule_slot_books_fixture_and_official(repo: Repository) -> None:
    setup, _bracket, semis = seeded_playoff(repo, name="Schedule Cup")
    referee = make_official(repo, "Semi Ref")
    outcome = _schedule(repo, semis[0],
                        venue_id=int(setup["venue"]["id"]),
                        official_id=int(referee["id"]))
    assert outcome["slot"]["status"] == "scheduled"
    assert outcome["slot"]["fixture_id"] == outcome["fixture"]["id"]
    assert outcome["fixture"]["round_number"] == 1
    assert outcome["assignment"]["official_id"] == referee["id"]
    with refused("slot_not_schedulable"):
        _schedule(repo, outcome["slot"], scheduled_on="2026-10-17")


def test_schedule_slot_venue_and_official_conflicts(repo: Repository) -> None:
    setup, _cup, semis = seeded_playoff(repo, name="Clash Cup")
    busy_ref = make_official(repo, "Busy Semi Ref")
    _schedule(repo, semis[0], venue_id=int(setup["venue"]["id"]),
              official_id=int(busy_ref["id"]))
    with refused("fixture_conflict", message="venue_pitch_booked:"):
        _schedule(repo, semis[1], venue_id=int(setup["venue"]["id"]))
    with refused("assignment_conflict", message="already covers"):
        _schedule(repo, semis[1], venue_id=int(setup["venue"]["id"]),
                  pitch=2, official_id=int(busy_ref["id"]))
    # The failed official assignment rolled its fixture back too.
    assert repo.count("fixture") == 7  # six league fixtures plus one semi


def test_two_legged_slot_books_return_fixture(repo: Repository) -> None:
    setup, _bracket, semis = seeded_playoff(repo, name="Return Cup", legs=2)
    with refused("slot_return_required"):
        _schedule(repo, semis[0], venue_id=int(setup["venue"]["id"]))
    outcome = _schedule(repo, semis[0],
                        venue_id=int(setup["venue"]["id"]),
                        return_on="2026-10-17", return_kickoff_at="15:00")
    first_leg, return_leg = outcome["fixture"], outcome["return_fixture"]
    assert return_leg["home_team_id"] == first_leg["away_team_id"]
    assert return_leg["away_team_id"] == first_leg["home_team_id"]
    one_leg = make_bracket(repo, setup, name="Single Cup")
    one_semi = seed_bracket(repo, one_leg)[0]
    with refused("slot_return_unexpected"):
        _schedule(repo, one_semi, scheduled_on="2026-10-24",
                  return_on="2026-10-31", return_kickoff_at="15:00")
