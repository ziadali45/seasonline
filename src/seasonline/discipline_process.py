"""Discipline process views: appeal windows and hearing boards.

Split from ``discipline_views`` at the process seam: these views
describe what happens after a sanction -- deadlines, hearings,
conflicts -- rather than the sanction itself.
"""

from __future__ import annotations

from collections import Counter

from seasonline.discipline_appeals import appeal_deadline
from seasonline.errors import require_input
from seasonline.repository import Repository
from seasonline.sql_shapes import CASE_PLAYER_LEFT_JOIN, CASE_TEAM_LEFT_JOIN
from seasonline.timeutil import as_of_date, parse_date


def case_appeal_window(repo: Repository, case_id: int, *, decided_on: str,
                       as_of: str, working_days: int = 5) -> dict[str, object]:
    """Appeal deadline and sanctions at stake for a decided case.

    The decision date is explicit because the case row does not store
    it; the deadline counts ``working_days`` working days after it
    (decision day excluded, weekends skipped).  ``open`` is inclusive
    of the deadline day.  Sanctions at stake are what an upheld
    appeal would lift or waive: active window_suspensions, imposed/invoiced
    fines and the recorded points deduction.  ``if_upheld`` and
    ``if_rejected`` spell both outcomes out in the same units, so an
    appellant sees exactly what lodging can and cannot change --
    matches already served stay served either way.
    """
    appeal_case = repo.get("discipline-case", case_id)
    decided = parse_date(decided_on, field="decided_on")
    appeal_assessed_on = as_of_date(as_of)
    deadline = appeal_deadline(decided, working_days)
    window_suspensions = repo.store.query(
        "SELECT id AS suspension_id, matches_banned, matches_served, status"
        " FROM suspensions WHERE case_id = ? ORDER BY id", (case_id,))
    fines = repo.store.query(
        "SELECT id AS fine_id, amount_cents, status FROM fines"
        " WHERE case_id = ? ORDER BY id", (case_id,))
    appeals = repo.store.query(
        "SELECT id AS appeal_id, lodged_on, status, fee_cents FROM appeals"
        " WHERE case_id = ? ORDER BY id", (case_id,))
    active_bans = [row for row in window_suspensions if row["status"] == "active"]
    matches_remaining = sum(
        max(0, int(row["matches_banned"]) - int(row["matches_served"] or 0))
        for row in active_bans)
    fines_at_stake = sum(
        int(row["amount_cents"]) for row in fines
        if row["status"] in ("imposed", "invoiced"))
    deduction = int(appeal_case["points_deducted"] or 0)
    if_upheld = {"suspensions_lifted": len(active_bans),
                 "matches_remaining_waived": matches_remaining,
                 "fine_waived_cents": fines_at_stake,
                 "points_restored": deduction}
    if_rejected = {"suspensions_lifted": 0,
                   "matches_remaining_waived": 0,
                   "fine_waived_cents": 0, "points_restored": 0,
                   "matches_still_to_serve": matches_remaining,
                   "fine_still_payable_cents": fines_at_stake,
                   "points_still_deducted": deduction}
    return {"case_id": case_id, "offence": appeal_case["offence"],
            "status": appeal_case["status"], "decided_on": decided_on,
            "as_of": as_of, "working_days": working_days,
            "appeal_deadline": deadline.isoformat(),
            "open": appeal_assessed_on <= deadline,
            "days_remaining": (deadline - appeal_assessed_on).days,
            "points_deducted": appeal_case["points_deducted"],
            "active_suspensions": active_bans,
            "fines_at_stake_cents": fines_at_stake,
            "if_upheld": if_upheld, "if_rejected": if_rejected,
            "fines": fines, "appeals": appeals,
            "appeal_already_open": any(
                row["status"] in ("lodged", "hearing") for row in appeals)}


def case_hearing_board(repo: Repository, *, on: str,min_notice_days: int = 7) -> dict[str, object]:
    """Hearings scheduled on ``on`` with notice and conflict flags.

    Cases and appeals both sit on hearing days; a player or team with
    two hearings the same day is flagged on every affected row, and
    notice shorter than ``min_notice_days`` from the reported date is
    flagged rather than silently accepted.  Charging a case into a
    day the subject already has a hearing refuses in ``case charge``.
    """
    board_day = parse_date(on, field="on")
    require_input(0 <= min_notice_days <= 60, "invalid_notice_days",
                  f"{min_notice_days}")
    case_rows = repo.store.query(
        "SELECT c.id AS case_id, c.offence, c.status, c.player_id,"
        " c.team_id, c.reported_on, c.hearing_on,"
        " p.full_name AS player, t.name AS team FROM discipline_cases c"
        + CASE_PLAYER_LEFT_JOIN
        + CASE_TEAM_LEFT_JOIN +
        " WHERE c.hearing_on = ? AND c.status IN ('charged','hearing')"
        " ORDER BY c.id", (on,))
    appeal_rows = repo.store.query(
        "SELECT a.id AS appeal_id, a.case_id, a.lodged_on, a.status,"
        " c.offence, c.player_id, c.team_id FROM appeals a"
        " JOIN discipline_cases c ON c.id = a.case_id"
        " WHERE a.hearing_on = ? AND a.status IN ('lodged','hearing')"
        " ORDER BY a.id", (on,))
    subjects = Counter(
        ("player", row["player_id"]) if row["player_id"] is not None
        else ("team", row["team_id"])
        for row in [*case_rows, *appeal_rows]
        if row["player_id"] is not None or row["team_id"] is not None)
    hearings: list[dict[str, object]] = []
    for hearing_row in case_rows:
        notice = (board_day - parse_date(str(hearing_row["reported_on"]))).days
        subject = (("player", hearing_row["player_id"])
                   if hearing_row["player_id"] is not None
                   else ("team", hearing_row["team_id"]))
        hearing_issues: list[str] = []
        if notice < min_notice_days:
            hearing_issues.append(f"notice_short:{notice}<{min_notice_days}")
        if subjects[subject] > 1:
            hearing_issues.append(f"subject_double_booked:{subject[0]}:{subject[1]}")
        hearings.append({
            "kind": "case", "case_id": hearing_row["case_id"],
            "appeal_id": None, "offence": hearing_row["offence"],
            "status": hearing_row["status"],
            "player_id": hearing_row["player_id"],
            "player": hearing_row["player"], "team_id": hearing_row["team_id"],
            "team": hearing_row["team"],
            "reported_on": hearing_row["reported_on"],
            "notice_days": notice, "issues": hearing_issues, "ready": not hearing_issues})
    for appeal_row in appeal_rows:
        subject = (("player", appeal_row["player_id"])
                   if appeal_row["player_id"] is not None
                   else ("team", appeal_row["team_id"]))
        hearing_issues = ([f"subject_double_booked:{subject[0]}:{subject[1]}"]
                  if subjects[subject] > 1 else [])
        hearings.append({
            "kind": "appeal", "case_id": appeal_row["case_id"],
            "appeal_id": appeal_row["appeal_id"],
            "offence": appeal_row["offence"], "status": appeal_row["status"],
            "player_id": appeal_row["player_id"], "player": None,
            "team_id": appeal_row["team_id"], "team": None,
            "reported_on": appeal_row["lodged_on"], "notice_days": None,
            "issues": hearing_issues, "ready": not hearing_issues})
    return {"on": on, "min_notice_days": min_notice_days,
            "hearing_count": len(hearings),
            "ready_count": sum(1 for item in hearings if item["ready"]),
            "conflicted_subjects": sorted(
                f"{kind}:{subject_id}" for (kind, subject_id), count
                in subjects.items() if count > 1),
            "hearings": hearings}
