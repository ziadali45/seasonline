"""Discipline: cases, hearings, suspensions, appeals, fines.

A decided case can impose a match ban (suspension), a fine (invoiced through
the finance domain) and a points deduction (read live by standings).  A
suspension is served by the player's team playing fixtures while it is
active; ``matches_served`` is recomputed from played fixtures, never typed.
An upheld appeal lifts the suspension and waives the fine.
"""

from __future__ import annotations

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date

CARD_POINTS = {"yellow-card": 1, "red-card": 3}
BAN_BY_OFFENCE = {
    "violent-conduct": 3,
    "spitting": 3,
    "abusive-language": 2,
    "denying-goal-chance": 1,
    "second-yellow": 1,
    "dissent": 1,
    "ineligible-player": 0,
    "crowd-trouble": 0,
    "other": 1,
}


def report_case(
    repo: Repository, *, offence: str, reported_on: str, actor: str, at: str,
    player_id: int | None = None, team_id: int | None = None,
    fixture_id: int | None = None, description: str = "",
) -> Row:
    parse_date(reported_on, field="reported_on")
    if player_id is None and team_id is None:
        raise InputError("case_subject", "a case needs a player or a team")
    return repo.create(
        "discipline-case",
        {
            "player_id": player_id, "team_id": team_id, "fixture_id": fixture_id,
            "offence": offence, "reported_on": reported_on,
            "description": description or None,
        },
        actor=actor, at=at, status="reported",
    )


def charge_case(repo: Repository, case_id: int, *, actor: str, at: str,
                hearing_on: str | None = None) -> Row:
    if hearing_on:
        parse_date(hearing_on, field="hearing_on")
    with repo.store.transaction():
        case = repo.get("discipline-case", case_id)
        if case["status"] != "reported":
            raise RefusalError("case_not_reported", f"case is {case['status']}")
        if hearing_on:
            repo.update("discipline-case", case_id, {"hearing_on": hearing_on},
                        actor=actor, at=at)
        return repo.transition("discipline-case", case_id, "charged",
                               actor=actor, at=at, domain=True)


def decide_case(
    repo: Repository, case_id: int, *, actor: str, at: str, decided_on: str,
    matches_banned: int | None = None, fine_cents: int = 0,
    points_deducted: int = 0, notes: str = "",
) -> dict[str, object]:
    """Decide a charged/hearing case; creates suspension and fine as needed."""
    parse_date(decided_on, field="decided_on")
    if fine_cents < 0 or points_deducted < 0:
        raise InputError("sanction_negative", "fine and deduction must not be negative")
    with repo.store.transaction():
        case = repo.get("discipline-case", case_id)
        if case["status"] not in ("charged", "hearing", "reported"):
            raise RefusalError("case_not_decidable", f"case is {case['status']}")
        ban = BAN_BY_OFFENCE.get(str(case["offence"]), 1) if matches_banned is None \
            else matches_banned
        if ban < 0:
            raise InputError("ban_negative", "matches banned must not be negative")
        if ban and case["player_id"] is None:
            raise RefusalError("ban_needs_player", "a match ban needs a player subject")
        repo.update(
            "discipline-case", case_id,
            {"fine_cents": fine_cents, "points_deducted": points_deducted,
             "decision_notes": notes or None},
            actor=actor, at=at,
        )
        decided = repo.transition("discipline-case", case_id, "decided",
                                  actor=actor, at=at, domain=True)
        suspension = None
        if ban:
            suspension = repo.create(
                "suspension",
                {
                    "player_id": int(case["player_id"]), "case_id": case_id,
                    "starts_on": decided_on, "matches_banned": ban,
                    "reason": f"{case['offence']} case {case_id}",
                },
                actor=actor, at=at, status="active",
            )
        fine = None
        if fine_cents:
            fine = repo.create(
                "fine",
                {
                    "team_id": case["team_id"], "player_id": case["player_id"],
                    "case_id": case_id, "imposed_on": decided_on,
                    "amount_cents": fine_cents,
                    "reason": f"{case['offence']} case {case_id}",
                },
                actor=actor, at=at, status="imposed",
            )
        return {"case": decided, "suspension": suspension, "fine": fine,
                "matches_banned": ban}


def dismiss_case(repo: Repository, case_id: int, *, actor: str, at: str,
                 reason: str) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        case = repo.get("discipline-case", case_id)
        if case["status"] in ("decided", "dismissed"):
            raise RefusalError("case_closed", f"case is {case['status']}")
        return repo.transition("discipline-case", case_id, "dismissed",
                               actor=actor, at=at, reason=reason, domain=True)


def lodge_appeal(
    repo: Repository, case_id: int, *, lodged_on: str, grounds: str,
    actor: str, at: str, fee_cents: int = 0,
) -> Row:
    parse_date(lodged_on, field="lodged_on")
    require_reason(grounds, code="grounds_required")
    with repo.store.transaction():
        case = repo.get("discipline-case", case_id)
        if case["status"] != "decided":
            raise RefusalError("appeal_needs_decision", f"case is {case['status']}")
        open_appeal = repo.store.query_one(
            "SELECT id FROM appeals WHERE case_id = ? AND status IN ('lodged','hearing')",
            (case_id,),
        )
        if open_appeal is not None:
            raise RefusalError("appeal_open", "an appeal is already open for this case")
        appeal = repo.create(
            "appeal",
            {"case_id": case_id, "lodged_on": lodged_on, "grounds": grounds,
             "fee_cents": fee_cents},
            actor=actor, at=at, status="lodged",
        )
        repo.transition("discipline-case", case_id, "appealed",
                        actor=actor, at=at, domain=True)
        return appeal


def decide_appeal(
    repo: Repository, appeal_id: int, *, uphold: bool, actor: str, at: str,
    notes: str = "",
) -> dict[str, object]:
    """Upholding lifts suspensions and waives fines from the case."""
    with repo.store.transaction():
        appeal = repo.get("appeal", appeal_id)
        if appeal["status"] not in ("lodged", "hearing"):
            raise RefusalError("appeal_not_open", f"appeal is {appeal['status']}")
        case_id = int(appeal["case_id"])
        repo.update("appeal", appeal_id, {"outcome_notes": notes or None},
                    actor=actor, at=at)
        decided = repo.transition(
            "appeal", appeal_id, "upheld" if uphold else "rejected",
            actor=actor, at=at, domain=True,
        )
        lifted = 0
        waived = 0
        if uphold:
            for suspension in repo.list_rows(
                "suspension", status="active", filters={"case_id": case_id}
            ):
                repo.transition("suspension", int(suspension["id"]), "lifted",
                                actor=actor, at=at, reason="appeal upheld", domain=True)
                lifted += 1
            for fine in repo.list_rows("fine", filters={"case_id": case_id}):
                if fine["status"] in ("imposed", "invoiced"):
                    repo.transition("fine", int(fine["id"]), "waived",
                                    actor=actor, at=at, reason="appeal upheld", domain=True)
                    waived += 1
            repo.update("discipline-case", case_id, {"points_deducted": 0},
                        actor=actor, at=at)
        repo.transition("discipline-case", case_id, "decided",
                        actor=actor, at=at, domain=True)
        return {"appeal": decided, "suspensions_lifted": lifted, "fines_waived": waived}


def player_banned_on(repo: Repository, player_id: int, *, on: str) -> Row | None:
    parse_date(on, field="on")
    return repo.store.query_one(
        "SELECT * FROM suspensions WHERE player_id = ? AND status = 'active'"
        " AND starts_on <= ? AND (ends_on IS NULL OR ends_on >= ?)"
        " ORDER BY starts_on LIMIT 1",
        (player_id, on, on),
    )


def refresh_suspensions(repo: Repository, *, as_of: str, actor: str, at: str) -> int:
    """Mark suspensions served once the player's team has played enough.

    Served matches are the team's played/forfeited fixtures on or after the
    suspension start, counted set-based per suspension.  Returns how many
    suspensions completed in this sweep.
    """
    parse_date(as_of, field="as_of")
    completed = 0
    with repo.store.transaction():
        active = repo.store.query(
            "SELECT s.id, s.player_id, s.starts_on, s.matches_banned,"
            " (SELECT COUNT(*) FROM fixtures f"
            "   JOIN registrations r ON r.team_id IN (f.home_team_id, f.away_team_id)"
            "   WHERE r.player_id = s.player_id AND r.status = 'approved'"
            "   AND f.status IN ('played','forfeited')"
            "   AND f.scheduled_on >= s.starts_on AND f.scheduled_on <= ?) AS served"
            " FROM suspensions s WHERE s.status = 'active'",
            (as_of,),
        )
        for row in active:
            served = int(row["served"] or 0)
            repo.set_derived("suspension", int(row["id"]),
                             {"matches_served": served}, at=at)
            if served >= int(row["matches_banned"]):
                repo.transition("suspension", int(row["id"]), "served",
                                actor=actor, at=at, domain=True)
                completed += 1
    return completed


def card_totals(repo: Repository, *, season_id: int) -> list[Row]:
    """Yellow/red counts per player in a season, worst first."""
    return repo.store.query(
        "SELECT p.id AS player_id, p.full_name,"
        " SUM(e.event_type = 'yellow-card') AS yellows,"
        " SUM(e.event_type = 'red-card') AS reds,"
        " SUM(CASE e.event_type WHEN 'yellow-card' THEN 1 WHEN 'red-card' THEN 3"
        "      ELSE 0 END) AS points"
        " FROM match_events e"
        " JOIN players p ON p.id = e.player_id"
        " JOIN fixtures f ON f.id = e.fixture_id"
        " JOIN divisions d ON d.id = f.division_id"
        " WHERE d.season_id = ? AND e.status != 'void'"
        " AND e.event_type IN ('yellow-card','red-card')"
        " GROUP BY p.id ORDER BY points DESC, p.full_name",
        (season_id,),
    )
