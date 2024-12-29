"""Bracket summary: alive, eliminated, champion and what remains.

Derived in one sweep over the bracket's slots.  Only losing a decided
slot eliminates a team (a bye is a win, not an elimination); the
champion is the decided final's winner and third place the decided
consolation slot's winner, each None until actually decided.
"""

from __future__ import annotations

from seasonline.domain_playoffs import bracket_and_division
from seasonline.playoff_integrity import SlotFact, audit_progression
from seasonline.repository import Repository
from seasonline.sql_shapes import BRACKET_SLOT_TEAMS

_ROUND_ORDER = ("round-of-64", "round-of-32", "round-of-16",
                "quarter-final", "semi-final", "final", "third-place")


def bracket_summary(repo: Repository, bracket_id: int) -> dict[str, object]:
    """Progression picture for one bracket, opening round to champion."""
    bracket, _division = bracket_and_division(repo, bracket_id)
    slots = repo.store.query(
        "SELECT s.round_name, s.slot_number, s.status, s.fixture_id," + BRACKET_SLOT_TEAMS +
        " WHERE s.bracket_id = ? ORDER BY s.round_name, s.slot_number", (bracket_id,))
    entrants: set[str] = set()
    eliminated: set[str] = set()
    champion: str | None = None
    third_place: str | None = None
    pending: list[dict[str, object]] = []
    rounds: dict[str, dict[str, int]] = {}
    for slot in slots:
        round_name = str(slot["round_name"])
        tally = rounds.setdefault( round_name, {"slots": 0, "decided": 0, "byes": 0, "pending": 0})
        tally["slots"] += 1
        sides = [name for name in (slot["home_team"], slot["away_team"])
                 if name is not None]
        entrants.update(sides)
        if slot["status"] in ("decided", "bye"):
            tally["decided"] += 1
            tally["byes"] += int(slot["status"] == "bye")
            eliminated.update(name for name in sides
                              if name != slot["winner"])
            if round_name == "final":
                champion = slot["winner"]
            if round_name == "third-place":
                third_place = slot["winner"]
        if slot["status"] in ("seeded", "scheduled"):
            tally["pending"] += 1
            pending.append({ "round_name": round_name,
                "slot_number": slot["slot_number"], "home_team": slot["home_team"],
                "away_team": slot["away_team"], "fixture_id": slot["fixture_id"]})
    alive = sorted(entrants - eliminated)
    ordered_rounds = [{"round_name": name, **rounds[name]}
                      for name in _ROUND_ORDER if name in rounds]
    return {"bracket_id": bracket_id, "name": bracket["name"],
            "status": bracket["status"], "seeds": bracket["seeds"], "legs": bracket["legs"],
            "away_goals_rule": bool(bracket["away_goals_rule"]),
            "entrants": sorted(entrants), "alive": alive,
            "eliminated": sorted(eliminated), "champion": champion,
            "third_place": third_place, "pending": pending, "rounds": ordered_rounds,
            "slots_total": bracket["slots_total"], "slots_decided": sum(tally["decided"]
                                 for tally in rounds.values())}


def bracket_progression_audit(repo: Repository, bracket_id: int) -> dict[str, object]:
    """Integrity audit of one stored bracket's progression.

    Reads every slot with its seeds and team names and hands the
    facts to the pure audit: a winner who never played the slot, a
    team twice in a round, or a final decided before its semi-finals
    are named findings, while a sound bracket reports its champion
    and completion.  The bracket's own status is reported beside
    the audit so a ``complete`` bracket with findings stands out.
    """
    audit_bracket, audit_division = bracket_and_division(repo, bracket_id)
    audit_rows = repo.store.query(
        "SELECT s.round_name, s.slot_number, s.status, s.home_seed, s.away_seed,"
        + BRACKET_SLOT_TEAMS + " WHERE s.bracket_id = ?"
        " ORDER BY s.slot_number, s.round_name", (bracket_id,))
    audit_facts = tuple(SlotFact(
        fact_round=str(audit_row["round_name"]),
        fact_slot=int(str(audit_row["slot_number"])),
        fact_status=str(audit_row["status"]),
        fact_home_team=(str(audit_row["home_team"])
                        if audit_row["home_team"] is not None else None),
        fact_away_team=(str(audit_row["away_team"])
                        if audit_row["away_team"] is not None else None),
        fact_winner=(str(audit_row["winner"])
                     if audit_row["winner"] is not None else None),
        fact_home_seed=(int(str(audit_row["home_seed"]))
                        if audit_row["home_seed"] is not None else None),
        fact_away_seed=(int(str(audit_row["away_seed"]))
                        if audit_row["away_seed"] is not None else None))
        for audit_row in audit_rows)
    audit_verdict = audit_progression(audit_facts)
    return {"bracket_id": bracket_id, "name": audit_bracket["name"],
            "division": audit_division["name"], "status": audit_bracket["status"],
            "sound": audit_verdict.audit_sound,
            "findings": list(audit_verdict.audit_findings),
            "slots": audit_verdict.audit_slots,
            "decided": audit_verdict.audit_decided,
            "pending": audit_verdict.audit_pending,
            "byes": audit_verdict.audit_byes,
            "completion_basis_points": audit_verdict.audit_completion_bp,
            "champion": audit_verdict.audit_champion}
