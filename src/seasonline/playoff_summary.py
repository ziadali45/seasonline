"""Bracket summary: alive, eliminated, champion and what remains.

Derived in one sweep over the bracket's slots.  Only losing a decided
slot eliminates a team (a bye is a win, not an elimination); the
champion is the decided final's winner and third place the decided
consolation slot's winner, each None until actually decided.
"""

from __future__ import annotations

from seasonline.domain_playoffs import bracket_and_division
from seasonline.errors import RefusalError
from seasonline.playoff_integrity import (
    SlotFact,
    TieRecord,
    aggregate_board,
    audit_advancement,
    audit_progression,
    audit_seeding,
    champion_path,
    cup_completion,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import BRACKET_DIVISION_JOIN, BRACKET_SLOT_TEAMS
from seasonline.timeutil import as_of_date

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


def _slot_fact(row: dict[str, object]) -> SlotFact:
    """One stored slot row as an audit fact; optional fields stay None."""
    def _text(key: str) -> str | None:
        return str(row[key]) if row[key] is not None else None

    def _seed(key: str) -> int | None:
        return int(str(row[key])) if row[key] is not None else None

    return SlotFact(fact_round=str(row["round_name"]),
                    fact_slot=int(str(row["slot_number"])),
                    fact_status=str(row["status"]),
                    fact_home_team=_text("home_team"),
                    fact_away_team=_text("away_team"),
                    fact_winner=_text("winner"),
                    fact_home_seed=_seed("home_seed"),
                    fact_away_seed=_seed("away_seed"))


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
    audit_facts = tuple(_slot_fact(audit_row) for audit_row in audit_rows)
    audit_verdict = audit_progression(audit_facts)
    audit_seeding_verdict = audit_seeding(
        audit_facts, entrants=int(str(audit_bracket["seeds"])))
    audit_advancement_findings = audit_advancement(audit_facts)
    audit_all_findings = (list(audit_verdict.audit_findings)
                          + list(audit_seeding_verdict.seeding_findings)
                          + list(audit_advancement_findings))
    return {"bracket_id": bracket_id, "name": audit_bracket["name"],
            "division": audit_division["name"], "status": audit_bracket["status"],
            "sound": not audit_all_findings, "findings": audit_all_findings,
            "progression_findings": list(audit_verdict.audit_findings),
            "seeding_findings": list(audit_seeding_verdict.seeding_findings),
            "advancement_findings": list(audit_advancement_findings),
            "slots": audit_verdict.audit_slots, "decided": audit_verdict.audit_decided,
            "pending": audit_verdict.audit_pending, "byes": audit_verdict.audit_byes,
            "completion_basis_points": audit_verdict.audit_completion_bp,
            "champion": audit_verdict.audit_champion}


def bracket_aggregate_board(repo: Repository, bracket_id: int) -> dict[str, object]:
    """Verify decided slots against their fixture scores.

    A decided slot linked to a played fixture is checked through
    the aggregate ladder with the fixture's score as the leg; a
    decided slot with no fixture (recorded by the tie or winner
    verb, whose scores are not stored on the slot) is listed as
    unverifiable rather than assumed sound, and a fixture without
    a score is named too.  The board is sound only when every
    verifiable tie agrees and nothing is left unverifiable.
    """
    board_bracket, _board_division = bracket_and_division(repo, bracket_id)
    board_rows = repo.store.query( "SELECT s.round_name, s.slot_number, s.status, s.fixture_id,"
        " f.home_score, f.away_score, f.status AS fixture_status,"
        + BRACKET_SLOT_TEAMS
        + " LEFT JOIN fixtures f ON f.id = s.fixture_id"
        " WHERE s.bracket_id = ? AND s.status = 'decided'"
        " ORDER BY s.slot_number, s.round_name", (bracket_id,))
    board_records: list[TieRecord] = []
    board_unverifiable: list[str] = []
    for board_row in board_rows:
        board_label = f"{board_row['round_name']}:{board_row['slot_number']}"
        if board_row["fixture_id"] is None:
            board_unverifiable.append(f"no_fixture:{board_label}")
        elif board_row["home_score"] is None or board_row["away_score"] is None:
            board_unverifiable.append(f"fixture_without_score:{board_label}")
        else:
            board_records.append(TieRecord( tie_round=str(board_row["round_name"]),
                tie_slot=int(str(board_row["slot_number"])), tie_team_a=str(board_row["home_team"]),
                tie_team_b=str(board_row["away_team"]),
                tie_legs=((int(str(board_row["home_score"])), int(str(board_row["away_score"]))),),
                tie_recorded_winner=(str(board_row["winner"])
                                     if board_row["winner"] is not None else None)))
    board_verdict = aggregate_board( tuple(board_records),
        away_goals_rule=bool(board_bracket["away_goals_rule"]))
    return {"bracket_id": bracket_id, "name": board_bracket["name"], "legs": board_bracket["legs"],
            "away_goals_rule": bool(board_bracket["away_goals_rule"]),
            "decided_slots": len(board_rows), "ties": board_verdict.board_ties,
            "verified": board_verdict.board_verified,
            "contradicted": board_verdict.board_contradicted,
            "undecided": board_verdict.board_undecided,
            "unrecorded": board_verdict.board_unrecorded, "unverifiable": board_unverifiable,
            "findings": list(board_verdict.board_findings),
            "decided_by": dict(board_verdict.board_decided_by),
            "sound": board_verdict.board_sound and not board_unverifiable}


def bracket_champion_path(repo: Repository, bracket_id: int) -> dict[str, object]:
    """The decided final winner's route, round by round.

    Refuses while the final is undecided -- there is no champion
    whose path could be traced, and naming a favourite as champion
    would invent the result.  Once decided, the pure path trace
    reports opponents, seed gaps, upsets and the hardest opponent
    beaten, with any inconsistency in the stored route as findings.
    """
    path_bracket, _path_division = bracket_and_division(repo, bracket_id)
    path_rows = repo.store.query(
        "SELECT s.round_name, s.slot_number, s.status, s.home_seed, s.away_seed,"
        + BRACKET_SLOT_TEAMS + " WHERE s.bracket_id = ?"
        " ORDER BY s.slot_number, s.round_name", (bracket_id,))
    path_facts = tuple(_slot_fact(path_row) for path_row in path_rows)
    path_champion = next((fact.fact_winner for fact in path_facts
                          if fact.fact_round == "final"
                          and fact.fact_status == "decided"), None)
    if path_champion is None:
        raise RefusalError("champion_undecided",
                           "the final is not decided; no champion path exists")
    path_verdict = champion_path(path_facts, path_champion)
    return {"bracket_id": bracket_id, "name": path_bracket["name"],
            "champion": path_verdict.path_champion,
            "wins": path_verdict.path_wins, "byes": path_verdict.path_byes,
            "upsets": path_verdict.path_upsets,
            "hardest_opponent": path_verdict.path_hardest_opponent,
            "findings": list(path_verdict.path_findings),
            "steps": [{"round_name": step.step_round, "slot_number": step.step_slot,
                       "opponent": step.step_opponent, "champion_seed": step.step_champion_seed,
                       "opponent_seed": step.step_opponent_seed, "seed_gap": step.step_seed_gap,
                       "outcome": step.step_outcome}
                      for step in path_verdict.path_steps]}


def season_cup_completion(repo: Repository, *, season_id: int,
                          as_of: str) -> dict[str, object]:
    """Completion integrity of every cup bracket in a season.

    Brackets are read through their divisions, slots grouped per
    bracket in one query, and the pure cup verdict judges stored
    status against decided slots, champions and progression
    findings.  A season with no brackets reports zero cups and
    ``all_complete`` false -- nothing entered is not everything done.
    """
    cup_season = repo.get("season", season_id)
    cup_day = as_of_date(as_of)
    cup_bracket_rows = repo.store.query( "SELECT b.id, b.name, b.status, d.name AS division"
        " FROM playoff_brackets b" + BRACKET_DIVISION_JOIN
        + " WHERE d.season_id = ? ORDER BY b.name, b.id", (season_id,))
    cup_slot_rows = repo.store.query( "SELECT s.bracket_id, s.round_name, s.slot_number, s.status,"
        " s.home_seed, s.away_seed," + BRACKET_SLOT_TEAMS
        + " JOIN playoff_brackets b ON b.id = s.bracket_id"
        " JOIN divisions d ON d.id = b.division_id"
        " WHERE d.season_id = ? ORDER BY s.bracket_id, s.slot_number", (season_id,))
    cup_facts_by_bracket: dict[int, list[SlotFact]] = {}
    for cup_row in cup_slot_rows:
        cup_facts_by_bracket.setdefault(int(str(cup_row["bracket_id"])), []).append(
            _slot_fact(cup_row))
    cup_verdict = cup_completion(tuple( (str(cup_bracket["name"]), str(cup_bracket["status"]),
         tuple(cup_facts_by_bracket.get(int(str(cup_bracket["id"])), ())))
        for cup_bracket in cup_bracket_rows))
    return {"season_id": season_id, "season": cup_season["name"],
            "as_of": cup_day.isoformat(), "brackets": len(cup_bracket_rows),
            "complete": cup_verdict.cup_complete, "in_progress": cup_verdict.cup_in_progress,
            "not_started": cup_verdict.cup_not_started,
            "all_complete": cup_verdict.cup_all_complete,
            "blockers": list(cup_verdict.cup_blockers), "cups": [{"name": standing.standing_name,
                      "status": standing.standing_status, "slots": standing.standing_slots,
                      "decided": standing.standing_decided,
                      "completion_basis_points": standing.standing_completion_bp,
                      "champion": standing.standing_champion,
                      "findings": list(standing.standing_findings)}
                     for standing in cup_verdict.cup_brackets]}


def _summary_str_list(value: object) -> list[str]:
    """String list from a board row, empty for anything else."""
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def bracket_integrity_summary(repo: Repository,
                              bracket_id: int) -> dict[str, object]:
    """One-row integrity verdict over progression and aggregates.

    Combines the progression audit and aggregate board for one
    bracket; the champion is named only when the audit found one.
    Sound requires both boards sound -- a bracket can progress
    cleanly while a recorded winner contradicts its fixture score,
    and either failure blocks honours sign-off.
    """
    summary_audit = bracket_progression_audit(repo, bracket_id)
    summary_aggregate = bracket_aggregate_board(repo, bracket_id)
    summary_findings = (_summary_str_list(summary_audit["findings"])
                        + _summary_str_list(summary_aggregate["findings"])
                        + _summary_str_list(summary_aggregate["unverifiable"]))
    return {"bracket_id": bracket_id, "name": summary_audit["name"],
            "status": summary_audit["status"],
            "sound": bool(summary_audit["sound"])
            and bool(summary_aggregate["sound"]),
            "champion": summary_audit["champion"],
            "slots": summary_audit["slots"],
            "decided": summary_audit["decided"],
            "completion_basis_points":
                summary_audit["completion_basis_points"],
            "verified_ties": summary_aggregate["verified"],
            "contradicted_ties": summary_aggregate["contradicted"],
            "findings": summary_findings}
