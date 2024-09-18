"""Batch eligibility audits and window/order views over stored rows.

These views load a whole division or season in a handful of batch
queries and evaluate coded rules in memory -- never one query per
registration -- so an audit stays cheap exactly when it matters most:
the week registration closes.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from seasonline.domain_eligibility import (
    is_youth_division,
    registration_window_dates,
)
from seasonline.eligibility_rules import age_band_codes
from seasonline.eligibility_windows import deadline_status, registration_quote
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    REGISTRATION_PLAYER_JOIN,
    REGISTRATION_TEAM_JOIN,
    active_suspension_clause,
)
from seasonline.timeutil import age_on, parse_date


def season_registration_window(
        repo: Repository, season_id: int, *, on: str, grace_days: int = 0,
        base_fee_cents: int = 0) -> dict[str, object]:
    """Registration window phase, late fee and live window_counts at ``on``.

    The window dates come from the season; ``grace_days`` and
    ``base_fee_cents`` are operator policy supplied per call (the
    season stores no fee), priced by the pure window engine: grace
    surcharges step 25/50/100 percent and a closed window quotes no
    fee at all rather than a number nobody may pay.
    """
    window_day = parse_date(on, field="on")
    window_season = repo.get("season", season_id)
    opens, closes = registration_window_dates(window_season)
    quote = registration_quote(opens, closes, grace_days, base_fee_cents, window_day)
    deadline = deadline_status(closes, window_day)
    window_counts = repo.store.query_one(
        "SELECT SUM(status = 'pending') AS pending,"
        " SUM(status = 'approved') AS approved,"
        " SUM(status = 'rejected') AS rejected FROM registrations"
        " WHERE season_id = ?", (season_id,)) or {}
    return {"season_id": season_id, "season": window_season["name"], "on": on,
            "opens_on": opens.isoformat(), "closes_on": closes.isoformat(),
            "phase": quote.phase, "fee_cents": quote.fee_cents,
            "base_fee_cents": base_fee_cents, "grace_days": grace_days,
            "days_until_open": quote.days_until_open,
            "days_late": quote.days_late,
            "days_until_close": quote.days_until_close,
            "deadline_status": deadline.status,
            "registrations_pending": int(window_counts.get("pending") or 0),
            "registrations_approved": int(window_counts.get("approved") or 0),
            "registrations_rejected": int(window_counts.get("rejected") or 0)}


def division_waitlist_order(
        repo: Repository, division_id: int, *, as_of: str,
        division_capacity: int | None = None) -> dict[str, object]:
    """Waitlist promotion order for a division at ``as_of``.

    Promotion is first-come: waiting entries order by ``joined_on``
    then id, and ``waitlist offer`` refuses to skip the head of that
    queue.  Offered entries are shown separately with their expiry;
    an offer past expiry at ``as_of`` is flagged, not silently
    re-queued -- expiring it is the respond verb's recorded act.
    """
    waitlist_day = parse_date(as_of, field="as_of")
    division, _season = repo.division_and_season(division_id)
    waitlist_rows = repo.store.query(
        "SELECT id, team_name, joined_on, status, offered_on,"
        " offer_expires_on FROM waitlist_entries WHERE division_id = ?"
        " AND status IN ('waiting','offered')"
        " ORDER BY joined_on, id", (division_id,))
    waiting: list[dict[str, object]] = []
    offered: list[dict[str, object]] = []
    for entry_row in waitlist_rows:
        joined = parse_date(str(entry_row["joined_on"]))
        entry = {"entry_id": entry_row["id"],
                 "team_name": entry_row["team_name"],
                 "joined_on": entry_row["joined_on"],
                 "days_waiting": (waitlist_day - joined).days}
        if entry_row["status"] == "waiting":
            waiting.append({"position": len(waiting) + 1, **entry})
        if entry_row["status"] != "waiting":
            expires = entry_row["offer_expires_on"]
            offered.append({**entry, "offered_on": entry_row["offered_on"],
                            "offer_expires_on": expires,
                            "offer_expired_at_as_of": bool(
                                expires and str(expires) < as_of)})
    active_teams = repo.store.scalar_int(
        "SELECT COUNT(*) FROM teams WHERE division_id = ?"
        " AND status = 'active'", (division_id,))
    return {"active_teams": active_teams, "division_id": division_id,
            "division": division["name"], "as_of": as_of,
            "division_capacity": division_capacity,
            "places_free": (None if division_capacity is None
                            else max(0, division_capacity - active_teams)),
            "next_to_offer": waiting[0]["entry_id"] if waiting else None,
            "waiting": waiting, "offered": offered}


def _registration_audit_codes(
        registration: Any, *, division: Any, opens: date, closes: date,
        season_start: date, youth: bool, clashes: dict[int, list[str]],
        suspended: set[int], roster_counts: Counter[int],
        shirt_counts: Counter[tuple[int, int]]) -> list[str]:
    """Audit codes for one registration against the batch-loaded facts.

    Pure judging over rows the caller already loaded: status,
    window, age band, season-wide clash, roster cap, suspension,
    youth consent and duplicated shirt, in that stable order.
    """
    audit_codes: list[str] = []
    if registration["player_status"] in ("retired", "archived"):
        audit_codes.append("player_status")
    if registration["team_status"] in ("withdrawn", "archived", "suspended"):
        audit_codes.append("team_status")
    registered = parse_date(str(registration["registered_on"]))
    if registered < opens:
        audit_codes.append("registration_not_open")
    if registered > closes:
        audit_codes.append("registration_closed")
    age = age_on(parse_date(str(registration["date_of_birth"])), season_start)
    audit_codes.extend(age_band_codes(age, division))
    others = [name for name in clashes.get(int(registration["player_id"]), [])
              if name != registration["team_name"]]
    if others:
        audit_codes.append("already_registered")
    if roster_counts[int(registration["team_id"])] > int(division["roster_max"]):
        audit_codes.append("roster_full")
    if int(registration["player_id"]) in suspended:
        audit_codes.append("player_suspended")
    if youth and not registration["consent_recorded"]:
        audit_codes.append("consent_missing")
    shirt = registration["shirt_number"]
    if shirt is not None and shirt_counts.get(
            (int(registration["team_id"]), int(shirt)), 0) > 1:
        audit_codes.append("shirt_duplicate")
    return audit_codes


def division_registration_audit(
        repo: Repository, division_id: int, *, on: str) -> dict[str, object]:
    """Batch re-check of every pending/approved registration in a division.

    Four batch queries load audited_registrations, season-wide clashes, roster
    counts and active suspensions; rules then evaluate in memory with
    the same stable audit_codes as ``eligibility_findings``, plus
    ``consent_missing`` and ``shirt_duplicate`` which only stored rows
    can exhibit.  This catches drift the write path should have
    prevented -- an age band tightened after approval, an import that
    duplicated a shirt -- and reports it as data, never repairing it.
    """
    audit_day = parse_date(on, field="on")
    division, season = repo.division_and_season(division_id)
    audit_season_id = int(season["id"])
    audited_registrations = repo.store.query(
        "SELECT r.id AS registration_id, r.player_id, r.team_id, r.status,"
        " r.registered_on, r.shirt_number, r.consent_recorded,"
        " p.full_name, p.date_of_birth, p.status AS player_status,"
        " t.name AS team_name, t.status AS team_status" + REGISTRATION_PLAYER_JOIN +
        REGISTRATION_TEAM_JOIN +
        " WHERE t.division_id = ? AND r.season_id = ?"
        " AND r.status IN ('pending','approved')"
        " ORDER BY t.name, p.full_name, r.id", (division_id, audit_season_id))
    clashes: dict[int, list[str]] = {}
    for clash in repo.store.query(
            "SELECT r.player_id, t.name AS team_name FROM registrations r"
            + REGISTRATION_TEAM_JOIN + " WHERE r.season_id = ?"
            " AND r.status IN ('pending','approved')", (audit_season_id,)):
        clashes.setdefault(int(clash["player_id"]), []).append(
            str(clash["team_name"]))
    suspended = {int(row["player_id"]) for row in repo.store.query(
        "SELECT player_id FROM suspensions WHERE "
        + active_suspension_clause(),
        (audit_day.isoformat(), audit_day.isoformat()))}
    roster_counts = Counter(int(item["team_id"]) for item in audited_registrations)
    shirt_counts = Counter(
        (int(item["team_id"]), int(item["shirt_number"]))
        for item in audited_registrations if item["shirt_number"] is not None)
    opens, closes = registration_window_dates(season)
    season_start = parse_date(str(season["starts_on"]))
    youth = is_youth_division(division)
    rows: list[dict[str, object]] = []
    by_code: dict[str, int] = {}
    team_names: dict[int, str] = {}
    team_outcomes: dict[int, Counter[str]] = {}
    team_code_counts: dict[int, Counter[str]] = {}
    for registration in audited_registrations:
        audit_codes = _registration_audit_codes(
            registration, division=division, opens=opens, closes=closes,
            season_start=season_start, youth=youth, clashes=clashes,
            suspended=suspended, roster_counts=roster_counts,
            shirt_counts=shirt_counts)
        for code in audit_codes:
            by_code[code] = by_code.get(code, 0) + 1
        audit_team_id = int(registration["team_id"])
        team_names[audit_team_id] = str(registration["team_name"])
        outcomes = team_outcomes.setdefault(audit_team_id, Counter())
        outcomes["checked"] += 1
        outcomes["clean" if not audit_codes else "flagged"] += 1
        team_code_counts.setdefault(audit_team_id, Counter()).update(audit_codes)
        rows.append({"registration_id": registration["registration_id"],
                     "player_id": registration["player_id"],
                     "player": registration["full_name"],
                     "team": registration["team_name"],
                     "status": registration["status"], "codes": audit_codes,
                     "clean": not audit_codes})
    summaries = [
        {"team_id": summary_team_id, "team": team_names[summary_team_id],
         "checked": team_outcomes[summary_team_id]["checked"],
         "clean": team_outcomes[summary_team_id]["clean"],
         "flagged": team_outcomes[summary_team_id]["flagged"],
         "codes": dict(sorted(
             team_code_counts[summary_team_id].items()))}
        for summary_team_id in sorted(
            team_names, key=lambda team_id: team_names[team_id])]
    return {"registrations": rows, "division_id": division_id,
            "division": division["name"], "season_id": audit_season_id, "on": on,
            "registrations_checked": len(rows),
            "clean": sum(1 for row in rows if row["clean"]),
            "flagged": sum(1 for row in rows if not row["clean"]),
            "findings_by_code": dict(sorted(by_code.items())),
            "team_summaries": summaries}
