"""Discipline: cases, hearings, suspensions, appeals, fines.

A decided case can impose a match ban (suspension), a fine (invoiced through
the finance domain) and a points deduction (read live by standings).  A
suspension is served by the player's team playing fixtures while it is
active; ``matches_served`` is recomputed from played fixtures, never typed.
An upheld appeal lifts the suspension and waives the fine.
"""

from __future__ import annotations

from seasonline.discipline_case_appeals import (
    card_totals,
    decide_appeal,
    lodge_appeal,
    player_banned_on,
    refresh_suspensions,
)
from seasonline.errors import (
    InputError,
    RefusalError,
    refuse_status,
    require_status,
)
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date

__all__ = ["card_totals", "decide_appeal", "lodge_appeal",
           "player_banned_on", "refresh_suspensions"]

CARD_POINTS = {"yellow-card": 1, "red-card": 3}
BAN_BY_OFFENCE = {"violent-conduct": 3,
    "spitting": 3, "abusive-language": 2,
    "denying-goal-chance": 1, "second-yellow": 1,
    "dissent": 1, "ineligible-player": 0,
    "crowd-trouble": 0, "other": 1,}


def report_case(repo: Repository, *, offence: str, reported_on: str, actor: str, at: str,
    player_id: int | None = None, team_id: int | None = None,
    fixture_id: int | None = None, description: str = "",) -> Row:
    parse_date(reported_on, field="reported_on")
    if player_id is None and team_id is None:
        raise InputError("case_subject", "a case needs a player or a team")
    return repo.create("discipline-case",
        {"player_id": player_id, "team_id": team_id, "fixture_id": fixture_id,
            "offence": offence, "reported_on": reported_on, "description": description or None,},
        actor=actor, at=at, status="reported",)


@atomic("charge_case")
def charge_case(repo: Repository, case_id: int, *, actor: str, at: str,
                hearing_on: str | None = None) -> Row:
    if hearing_on:
        parse_date(hearing_on, field="hearing_on")
    charged_case = repo.get("discipline-case", case_id)
    require_status(charged_case, ("reported",), "case_not_reported", "case")
    if hearing_on:
        charge_hearing_clash = repo.store.query_one(
            "SELECT id FROM discipline_cases WHERE hearing_on = ? AND id != ?"
            " AND status IN ('charged','hearing')"
            " AND ((? IS NOT NULL AND player_id = ?)"
            "      OR (? IS NOT NULL AND team_id = ?)) LIMIT 1",
            (hearing_on, case_id, charged_case["player_id"],
             charged_case["player_id"], charged_case["team_id"], charged_case["team_id"]))
        if charge_hearing_clash is not None:
            raise RefusalError("hearing_conflict", f"subject already has a hearing on {hearing_on} "
                f"(case {charge_hearing_clash['id']})")
        repo.update("discipline-case", case_id, {"hearing_on": hearing_on}, actor=actor, at=at)
    return repo.domain_transition("discipline-case", case_id, "charged", actor, at)


@atomic("decide_case")
def decide_case(repo: Repository, case_id: int, *, actor: str, at: str, decided_on: str,
    matches_banned: int | None = None, fine_cents: int = 0,
    points_deducted: int = 0, notes: str = "",) -> dict[str, object]:
    """Decide a charged/hearing case; creates suspension and fine as needed."""
    parse_date(decided_on, field="decided_on")
    if fine_cents < 0 or points_deducted < 0:
        raise InputError("sanction_negative", "fine and deduction must not be negative")
    decided_case = repo.get("discipline-case", case_id)
    require_status(decided_case, ("charged", "hearing", "reported"), "case_not_decidable", "case")
    ban = BAN_BY_OFFENCE.get(str(decided_case["offence"]), 1) if matches_banned is None \
        else matches_banned
    if ban < 0:
        raise InputError("ban_negative", "matches banned must not be negative")
    if ban and decided_case["player_id"] is None:
        raise RefusalError("ban_needs_player", "a match ban needs a player subject")
    if points_deducted and decided_case["team_id"] is None:
        raise RefusalError("deduction_needs_team",
                           "a points deduction needs a team subject")
    repo.update("discipline-case", case_id,
        {"fine_cents": fine_cents, "points_deducted": points_deducted,
         "decided_on": decided_on,
         "decision_notes": notes or None}, actor=actor, at=at,)
    decide_decided = repo.domain_transition("discipline-case", case_id, "decided", actor, at)
    suspension = None
    decide_case_reason = f"{decided_case['offence']} case {case_id}"
    if ban:
        suspension = repo.create("suspension",
            {"player_id": int(decided_case["player_id"]), "case_id": case_id,
                "starts_on": decided_on, "matches_banned": ban,
                "reason": decide_case_reason,}, actor=actor, at=at, status="active",)
    fine = None
    if fine_cents:
        fine = repo.create("fine",
            {"team_id": decided_case["team_id"], "player_id": decided_case["player_id"],
                "case_id": case_id, "imposed_on": decided_on, "amount_cents": fine_cents,
                "reason": decide_case_reason,}, actor=actor, at=at, status="imposed",
        )
    return {"case": decide_decided, "suspension": suspension, "fine": fine, "matches_banned": ban}


@atomic("dismiss_case", reason=True)
def dismiss_case(repo: Repository, case_id: int, *, actor: str, at: str, reason: str) -> Row:
    dismiss_dismissed_case = repo.get("discipline-case", case_id)
    # An appealed case is owned by its open appeal: dismissing it here
    # would let appeal close resurrect it to ``decided`` unchecked.
    refuse_status(dismiss_dismissed_case, ("appealed",), "case_appeal_open", "case")
    refuse_status(dismiss_dismissed_case, ("decided", "dismissed"), "case_closed", "case")
    return repo.domain_transition("discipline-case", case_id, "dismissed", actor, at, reason=reason)
