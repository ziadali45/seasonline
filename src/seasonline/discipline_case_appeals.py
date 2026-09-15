"""Appeals, suspension serving and card totals over stored rows.

Split from ``domain_discipline`` at the appeal seam: case
reporting, charging and deciding stay there, while lodging and
deciding appeals, ban checks, suspension refresh and card totals
live here.  ``domain_discipline`` re-exports the public names.
"""

from __future__ import annotations

from seasonline.discipline_appeals import appeal_deadline
from seasonline.errors import RefusalError, require_reason, require_status
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    CARD_TOTALS_COLUMNS,
    EVENT_FIXTURE_JOIN,
    EVENT_PLAYER_JOIN,
    FIXTURE_DIVISION_JOIN,
    SEASON_WHERE,
    SUSPENSION_CASE_JOINS,
    active_suspension_clause,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date


@atomic("lodge_appeal")
def lodge_appeal(
    repo: Repository, case_id: int, *, lodged_on: str, grounds: str,
    actor: str, at: str, fee_cents: int = 0,
    decided_on: str | None = None, working_days: int = 5,) -> Row:
    lodged = parse_date(lodged_on, field="lodged_on")
    require_reason(grounds, code="grounds_required")
    appealed_case = repo.get("discipline-case", case_id)
    require_status(appealed_case, ("decided",), "appeal_needs_decision", "case")
    # The stored decision date governs the deadline; a caller-supplied
    # date that disagrees is refused, never used to extend the window.
    stored_decided = appealed_case.get("decided_on")
    if decided_on is not None and stored_decided and decided_on != stored_decided:
        raise RefusalError("appeal_decided_on_mismatch",
            f"case decided {stored_decided}, not {decided_on}")
    effective_decided = stored_decided or decided_on
    if effective_decided is None:
        raise RefusalError("appeal_decided_on_required",
            "appeal deadline needs the case decision date")
    deadline = appeal_deadline(
        parse_date(str(effective_decided), field="decided_on"), working_days)
    if lodged > deadline:
        raise RefusalError("appeal_late",
            f"appeal lodged {lodged_on} after deadline {deadline}")
    # One appeal per decided case: a withdrawn appeal spends the
    # right just as an upheld or rejected one does.
    prior_appeal = repo.store.query_one(
        "SELECT id FROM appeals WHERE case_id = ? "
        "AND status IN ('upheld','rejected','withdrawn')", (case_id,))
    if prior_appeal is not None:
        raise RefusalError("appeal_repeat",
            "this decision was already appealed")
    open_appeal = repo.store.query_one(
        "SELECT id FROM appeals WHERE case_id = ? AND status IN ('lodged','hearing')", (case_id,),
    )
    if open_appeal is not None:
        raise RefusalError("appeal_open", "an appeal is already open for this case")
    appeal = repo.create("appeal",
        {"case_id": case_id, "lodged_on": lodged_on, "grounds": grounds, "fee_cents": fee_cents},
        actor=actor, at=at, status="lodged",)
    repo.domain_transition("discipline-case", case_id, "appealed", actor, at)
    return appeal


@atomic("decide_appeal")
def decide_appeal(
    repo: Repository, appeal_id: int, *, uphold: bool, actor: str, at: str,
    notes: str = "",) -> dict[str, object]:
    """Upholding lifts suspensions and waives fines from the case."""
    appeal = repo.get("appeal", appeal_id)
    require_status(appeal, ("lodged", "hearing"), "appeal_not_open", "appeal")
    case_id = int(appeal["case_id"])
    require_status(repo.get("discipline-case", case_id), ("appealed",),
                   "case_not_appealed", "case")
    repo.update("appeal", appeal_id, {"outcome_notes": notes or None}, actor=actor, at=at)
    decided = repo.domain_transition("appeal", appeal_id, "upheld" if uphold else "rejected",
        actor, at,)
    lifted = 0
    waived = 0
    if uphold:
        for suspension in repo.list_rows(
            "suspension", status="active", filters={"case_id": case_id}):
            repo.domain_transition("suspension", int(suspension["id"]), "lifted",
                actor, at, reason="appeal upheld")
            lifted += 1
        for fine in repo.list_rows("fine", filters={"case_id": case_id}):
            if fine["status"] in ("imposed", "invoiced"):
                repo.domain_transition("fine", int(fine["id"]), "waived",
                    actor, at, reason="appeal upheld")
                waived += 1
        repo.update("discipline-case", case_id, {"points_deducted": 0}, actor=actor, at=at)
    repo.domain_transition("discipline-case", case_id, "decided", actor, at)
    return {"appeal": decided, "suspensions_lifted": lifted, "fines_waived": waived}


def player_banned_on(repo: Repository, player_id: int, *, on: str) -> Row | None:
    banned_day = parse_date(on, field="on").isoformat()
    return repo.store.query_one("SELECT * FROM suspensions WHERE player_id = ? AND "
        + active_suspension_clause() + " ORDER BY starts_on LIMIT 1",
        (player_id, banned_day, banned_day),)


@atomic("refresh_suspensions", as_of=True)
def refresh_suspensions(repo: Repository, *, as_of: str, actor: str, at: str) -> int:
    """Mark suspensions served once the player's team has played enough.

    Served matches are the team's played/forfeited fixtures on or after the
    suspension start, counted set-based per suspension; the offence
    fixture itself never serves the ban it created.  A suspension
    arising from a case tied to a fixture is scoped to that fixture's
    division: fixtures in other competitions do not serve it.  A
    suspension with no case fixture counts in every competition.
    Returns how many suspensions completed in this sweep.
    """
    served_through = parse_date(as_of, field="as_of").isoformat()
    completed = 0
    active = repo.store.query("SELECT s.id, s.player_id, s.starts_on, s.matches_banned,"
        " (SELECT COUNT(*) FROM fixtures f"
        "   JOIN registrations r ON r.team_id IN (f.home_team_id, f.away_team_id)"
        "   WHERE r.player_id = s.player_id AND r.status = 'approved'"
        "   AND f.status IN ('played','forfeited')"
        "   AND (cf.division_id IS NULL OR f.division_id = cf.division_id)"
        "   AND (c.fixture_id IS NULL OR f.id != c.fixture_id)"
        "   AND f.scheduled_on >= s.starts_on AND f.scheduled_on <= ?) AS served"
        " FROM suspensions s" + SUSPENSION_CASE_JOINS
        + " WHERE s.status = 'active'", (served_through,),
    )
    for suspension_row in active:
        served = int(suspension_row["served"] or 0)
        repo.set_derived("suspension", int(suspension_row["id"]), {"matches_served": served}, at=at)
        if served >= int(suspension_row["matches_banned"]):
            repo.domain_transition("suspension", int(suspension_row["id"]), "served", actor, at)
            completed += 1
    return completed


def card_totals(repo: Repository, *, season_id: int) -> list[Row]:
    """Yellow/red counts per player in a season, worst first."""
    return repo.store.query("SELECT p.id AS player_id, p.full_name,"
        + CARD_TOTALS_COLUMNS + " FROM match_events e"
        + EVENT_PLAYER_JOIN
        + EVENT_FIXTURE_JOIN + FIXTURE_DIVISION_JOIN +
        SEASON_WHERE + " AND e.status != 'void'"
        " AND e.event_type IN ('yellow-card','red-card')"
        " GROUP BY p.id ORDER BY points DESC, p.full_name", (season_id,),
    )
