"""Bracket completion, honours ceremony recording, trophy allocation.

The ceremony is the write that turns a decided bracket into stored
honours: one ``honours-ceremony`` row naming the podium, plus one
decided team award per placement under its trophy name.  It refuses
while the bracket or third-place slot is open, before the final's
date, or outside the playoffs/awards/complete phases -- presenting
honours early is exactly the error the pure verdict names.
"""

from __future__ import annotations

from seasonline import season_lifecycle as life
from seasonline.domain_playoffs import bracket_and_division
from seasonline.errors import RefusalError
from seasonline.playoff_awards import allocate_team_award
from seasonline.playoff_honours import (
    SlotOutcome,
    allocate_honours,
    ceremony_blockers,
)
from seasonline.repository import Repository, atomic, json_ids
from seasonline.timeutil import parse_date


def _slot_outcomes(repo: Repository, bracket_id: int) -> tuple[SlotOutcome, ...]:
    slot_rows = repo.store.query(
        "SELECT round_name, status, home_team_id, away_team_id,"  # podium slots
        " winner_team_id, home_seed, away_seed FROM bracket_slots"
        " WHERE bracket_id = ? AND round_name IN ('final','third-place')"
        " ORDER BY round_name", (bracket_id,))
    return tuple(SlotOutcome(
        str(row["round_name"]), str(row["status"]), row["home_team_id"],
        row["away_team_id"], row["winner_team_id"], row["home_seed"],
        row["away_seed"]) for row in slot_rows)


def _final_on(repo: Repository, bracket_id: int) -> str | None:
    row = repo.store.query_one(
        "SELECT f.scheduled_on AS final_on FROM bracket_slots s"
        " JOIN fixtures f ON f.id = s.fixture_id"
        " WHERE s.bracket_id = ? AND s.round_name = 'final'", (bracket_id,))
    return str(row["final_on"]) if row is not None else None


def bracket_completion(repo: Repository, bracket_id: int, *, as_of: str
                       ) -> dict[str, object]:  # completion picture
    """Finals/third-place completion picture with ceremony blockers."""
    parse_date(as_of, field="as_of")  # ceremony date must be a real day
    bracket, division = bracket_and_division(repo, bracket_id)
    season = repo.get("season", int(division["season_id"]))
    phase = life.phase_of_status(str(season["status"]))
    verdict = allocate_honours(str(bracket["name"]), str(bracket["status"]),
                               _slot_outcomes(repo, bracket_id))
    blockers = ceremony_blockers(verdict, season_phase=phase, held_on=as_of,
                                 final_on=_final_on(repo, bracket_id))
    names = {int(row["id"]): str(row["name"]) for row in repo.store.query(
        "SELECT id, name FROM teams WHERE id IN"
        " (SELECT value FROM json_each(?))",
        (json_ids([p.team_id for p in verdict.placements]),))} \
        if verdict.placements else {}
    ceremony = repo.store.query_one(
        "SELECT * FROM honours_ceremonies WHERE bracket_id = ?", (bracket_id,))
    return {"bracket_id": bracket_id, "bracket": bracket["name"],
            "status": bracket["status"], "season_id": int(division["season_id"]),
            "season_phase": phase, "as_of": as_of,
            "placements": [{"place": p.place, "team_id": p.team_id,
                            "team": names.get(p.team_id), "seed": p.seed,
                            "trophy": p.trophy} for p in verdict.placements],
            "blockers": list(blockers), "ready": not blockers,
            "ceremony": ceremony}


@atomic("record_honours_ceremony")
def record_ceremony(repo: Repository, bracket_id: int, *, held_on: str,
                    actor: str, at: str, venue_id: int | None = None,
                    notes: str = "") -> dict[str, object]:
    """Hold the ceremony: store the podium and allocate trophy awards."""
    parse_date(held_on, field="held_on")
    completion = bracket_completion(repo, bracket_id, as_of=held_on)
    if completion["ceremony"] is not None:
        raise RefusalError("ceremony_exists",
                           "this bracket already has an honours ceremony")
    blockers = [str(item) for item in completion["blockers"]] \
        if isinstance(completion["blockers"], list) else []
    if blockers:  # podium or timing not ready to present
        raise RefusalError("honours_blocked", "; ".join(blockers))
    season_id = int(str(completion["season_id"]))
    raw_placements = completion["placements"]
    placements: list[dict[str, object]] = (
        raw_placements if isinstance(raw_placements, list) else [])
    by_place = {int(str(p["place"])): int(str(p["team_id"])) for p in placements}
    ceremony = repo.create("honours-ceremony",
        {"season_id": season_id, "bracket_id": bracket_id,
         "held_on": held_on, "venue_id": venue_id,
         "champion_team_id": by_place.get(1),
         "runner_up_team_id": by_place.get(2),
         "third_place_team_id": by_place.get(3),
         "notes": notes or None},
        actor=actor, at=at, status="scheduled")
    ceremony = repo.domain_transition(
        "honours-ceremony", int(ceremony["id"]), "held", actor, at)
    awards = []
    for placement in placements:
        awards.append(allocate_team_award(
            repo, season_id, name=str(placement["trophy"]),
            team_id=int(str(placement["team_id"])), awarded_on=held_on,
            actor=actor, at=at, citation=f"{completion['bracket']} place {placement['place']}"))
    return {"ceremony": ceremony, "awards": awards,
            "placements": placements, "bracket_id": bracket_id,
            "season_id": season_id, "held_on": held_on}
