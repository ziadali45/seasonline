"""Scheduling bracket slots as fixtures, with officials attached.

A seeded slot becomes a real fixture through the ordinary scheduling
path, so venue-pitch, team-overlap, rest-day and season-phase rules
apply unchanged; the slot then points at its fixture and moves to
``scheduled``.  Two-legged brackets may book the return leg in the
same call (home and away swapped); naming a return date for a
one-legged bracket, or omitting it for a two-legged one, refuses.
An official named here is assigned inside the same transaction, so a
conflicted appointment rolls the fixture back with it.
"""

from __future__ import annotations

from seasonline import domain_officials, domain_scheduling
from seasonline.errors import RefusalError, require_status
from seasonline.playoff_bracket import field_plan
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date, parse_time


def _round_number(bracket: Row, slot: Row) -> int:
    """Fixture round for a slot: opening round is 1, final is last."""
    plan = field_plan(int(bracket["seeds"]))
    return plan.rounds.index(str(slot["round_name"])) + 1


@atomic("schedule_bracket_slot")
def schedule_slot(
    repo: Repository, slot_id: int, *, scheduled_on: str, kickoff_at: str,
    actor: str, at: str, venue_id: int | None = None, pitch: int = 1,
    official_id: int | None = None, assignment_role: str = "referee",
    return_on: str | None = None,
    return_kickoff_at: str | None = None) -> dict[str, object]:
    """Book a seeded slot's fixture (and return leg) plus its official."""
    slot = repo.get("bracket-slot", slot_id)
    require_status(slot, ("seeded",), "slot_not_schedulable", "slot")
    if slot["fixture_id"] is not None:
        raise RefusalError("slot_already_scheduled",
                           f"slot already has fixture {slot['fixture_id']}")
    bracket = repo.get("playoff-bracket", int(slot["bracket_id"]))
    two_legged = int(bracket["legs"]) == 2
    if two_legged and (return_on is None or return_kickoff_at is None):
        raise RefusalError("slot_return_required",
                           "a two-legged slot needs its return leg date")
    if not two_legged and return_on is not None:
        raise RefusalError("slot_return_unexpected",
                           "a one-legged slot takes no return leg date")
    parse_date(scheduled_on, field="scheduled_on")
    parse_time(kickoff_at, field="kickoff_at")
    home_id, away_id = int(slot["home_team_id"]), int(slot["away_team_id"])
    fixture = domain_scheduling.schedule_fixture(
        repo, division_id=int(bracket["division_id"]),
        home_team_id=home_id, away_team_id=away_id,
        round_number=_round_number(bracket, slot),
        scheduled_on=scheduled_on, kickoff_at=kickoff_at,
        venue_id=venue_id, pitch=pitch, actor=actor, at=at)
    return_fixture: Row | None = None
    if two_legged:
        return_fixture = domain_scheduling.schedule_fixture(
            repo, division_id=int(bracket["division_id"]),
            home_team_id=away_id, away_team_id=home_id,
            round_number=_round_number(bracket, slot),
            scheduled_on=str(return_on),
            kickoff_at=str(return_kickoff_at),
            venue_id=venue_id, pitch=pitch, actor=actor, at=at)
    assignment: Row | None = None
    if official_id is not None:
        assignment = domain_officials.assign_official(
            repo, fixture_id=int(fixture["id"]), official_id=official_id,
            assignment_role=assignment_role, actor=actor, at=at)
    repo.update("bracket-slot", slot_id,
                {"fixture_id": int(fixture["id"])}, actor=actor, at=at)
    scheduled_slot = repo.domain_transition(
        "bracket-slot", slot_id, "scheduled", actor, at)
    return {"slot": scheduled_slot, "fixture": fixture,
            "return_fixture": return_fixture, "assignment": assignment}
