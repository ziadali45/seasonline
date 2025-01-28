"""Matchday readiness: can this fixture actually be played?

Confirmation is gated on every blocker being clear: a venue, a confirmed
referee, both squads at or above the division roster minimum, and no
approved player under an active suspension on the fixture date.  Team
sheet status per side is reported alongside, informational only: a
missing or unlocked sheet does not block confirmation.  Readiness is
computed live at an explicit date and returned as data, so operators see
the full list rather than fixing one refusal at a time.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time

from seasonline.errors import InputError, RefusalError, require_status
from seasonline.matchday_planning import (
    ReadinessFacts,
    incident_follow_up,
    readiness_checklist,
)
from seasonline.repository import Repository, atomic, json_ids
from seasonline.sql_shapes import (
    APPROVED_SEASON_REGISTRATIONS,
    REGISTRATION_COUNT,
    SUSPENSION_PLAYER_JOIN,
    SUSPENSION_REGISTRATION_JOIN,
    json_in,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date, parse_moment, parse_time


def _squad_counts(repo: Repository, season_id: int, team_ids: str) -> dict[int, int]:
    """Approved registration counts per playing team, one query."""
    return {int(squad_row["team_id"]): int(squad_row["approved"])
        for squad_row in repo.store.query("SELECT team_id, COUNT(*) AS approved FROM registrations"
            " WHERE season_id = ? AND status = 'approved'"
            " AND " + json_in("team_id") + " GROUP BY team_id", (season_id, team_ids))}


def _hard_blockers(repo: Repository, fixture: Row, division: Row,
                   playing_ids: Sequence[int], team_ids: str, counts: dict[int, int],
                   referee: Row | None) -> tuple[list[str], int]:
    """Confirmation blockers in reading order, with suspension count.

    Status, venue and referee first, then squad minimums, then
    every approved player suspended on the fixture date by name.
    The count rides along because the scored checklist weighs
    suspensions under clearances, not as a second blocker list.
    """
    hard_blockers: list[str] = []
    if fixture["status"] not in ("scheduled", "confirmed"):
        hard_blockers.append(f"fixture is {fixture['status']}")
    if fixture["venue_id"] is None:
        hard_blockers.append("no venue assigned")
    if referee is None:
        hard_blockers.append("no confirmed referee")
    teams = repo.get_many("team", playing_ids)
    hard_minimum = int(division["roster_min"])
    for hard_team_id in playing_ids:
        hard_approved = counts.get(hard_team_id, 0)
        if hard_approved < hard_minimum:
            hard_name = teams[hard_team_id]["name"] if hard_team_id in teams else hard_team_id
            hard_blockers.append(f"{hard_name} has {hard_approved} approved players,"
                            f" division minimum is {hard_minimum}")
    hard_suspended = repo.store.query("SELECT p.full_name FROM suspensions s"
        + SUSPENSION_REGISTRATION_JOIN
        + "   AND r.status = 'approved' AND r.season_id = ?"
        + SUSPENSION_PLAYER_JOIN
        + " WHERE s.status = 'active' AND s.starts_on <= ?"
        " AND (s.ends_on IS NULL OR s.ends_on >= ?)"
        " AND " + json_in("r.team_id") + " ORDER BY p.full_name",
        (int(division["season_id"]), fixture["scheduled_on"], fixture["scheduled_on"], team_ids))
    for hard_row in hard_suspended:
        hard_blockers.append(f"{hard_row['full_name']} is suspended on {fixture['scheduled_on']}")
    return hard_blockers, len(hard_suspended)


def _readiness_facts(repo: Repository, fixture: Row, division: Row,
                     playing_ids: Sequence[int], team_ids: str,
                     counts: dict[int, int], referee: Row | None,
                     suspended_count: int) -> ReadinessFacts:
    """Scored-checklist facts: clearances, kit and communications.

    Clearances count approved players with no valid clearance
    covering the fixture date; kit needs both sides issued;
    communications need one sent message reaching either side.
    """
    readiness_season_id = int(division["season_id"])
    readiness_scheduled_on = str(fixture["scheduled_on"])
    readiness_minimum = int(division["roster_min"])
    missing_clearances = repo.store.scalar_int(REGISTRATION_COUNT + APPROVED_SEASON_REGISTRATIONS
        + " AND " + json_in("r.team_id")
        + " AND NOT EXISTS (SELECT 1 FROM medical_clearances c"
        "   WHERE c.player_id = r.player_id AND c.status = 'valid'"
        "   AND c.cleared_on <= ? AND c.expires_on >= ?)",
        (readiness_season_id, team_ids, readiness_scheduled_on, readiness_scheduled_on))
    kit_teams = repo.store.scalar_int("SELECT COUNT(DISTINCT team_id) FROM kit_items"
        " WHERE status = 'issued' AND quantity > 0"
        " AND " + json_in("team_id"), (team_ids,))
    readiness_communications_sent = repo.store.scalar_int(
        "SELECT COUNT(*) FROM communications WHERE status = 'sent'"
        " AND sent_on IS NOT NULL AND sent_on <= ?"
        " AND (audience = 'all-teams' OR division_id = ?"
        "      OR " + json_in("team_id") + ")",
        (readiness_scheduled_on, int(fixture["division_id"]), team_ids))
    return ReadinessFacts(venue_confirmed=fixture["venue_id"] is not None,
        officials_confirmed=referee is not None,
        squads_registered=all(counts.get(readiness_team_id, 0) >= readiness_minimum
                              for readiness_team_id in playing_ids),
        clearances_valid=missing_clearances == 0 and not suspended_count, kit_issued=kit_teams == 2,
        communications_sent=readiness_communications_sent > 0)


def _score_block(facts: ReadinessFacts, fixture: Row, readiness_on: date) -> dict[str, object]:
    """Checklist score fields, or the honest not-scored shape.

    The engine scores an assessment made before kickoff; after
    it there is no honest score, so the fields say so instead
    of back-dating a verdict the operator never saw.
    """
    score_kickoff = datetime.combine(parse_date(str(fixture["scheduled_on"]), field="scheduled_on"),
        parse_time(str(fixture["kickoff_at"])))
    score_assessed = datetime.combine(readiness_on, time.min)
    if score_assessed > score_kickoff:
        return {"score": None, "verdict": None, "completed_checks": [],
                "scored_blockers": [], "minutes_to_kickoff": None,
                "assessment_note": "as_of is after kickoff; not scored"}
    score_report = readiness_checklist(facts, score_kickoff, score_assessed)
    return {"score": score_report.score, "verdict": score_report.verdict,
        "completed_checks": list(score_report.completed), "scored_blockers": [
            {"name": score_name, "severity": score_severity, "weight": weight}
            for score_name, score_severity, weight in score_report.blockers],
        "minutes_to_kickoff": score_report.minutes_to_kickoff,
        "assessment_note": "hard readiness_blockers gate confirmation; the "
                           "score also weighs clearances, kit and "
                           "communications"}


def _sheet_rows(repo: Repository, fixture_id: int,
                playing_ids: Sequence[int]) -> list[dict[str, object]]:
    """Team-sheet status per side; a missing sheet reads as zeros."""
    sheet_sheets = {int(sheet_row["team_id"]): sheet_row
        for sheet_row in repo.store.query("SELECT team_id, status, starters, substitutes, formation"
            " FROM team_sheets WHERE fixture_id = ?", (fixture_id,))}
    rows: list[dict[str, object]] = []
    for team_id in playing_ids:
        sheet = sheet_sheets.get(team_id)
        if sheet is None:
            rows.append({"team_id": team_id, "sheet_status": None, "starters": 0, "substitutes": 0,
                         "formation": None})
        else:
            rows.append({"team_id": team_id, "sheet_status": sheet["status"],
                "starters": len(str(sheet["starters"]).split(",")),
                "substitutes": (len(str(sheet["substitutes"]).split(","))
                                if sheet["substitutes"] else 0), "formation": sheet["formation"]})
    return rows


def fixture_readiness(repo: Repository, fixture_id: int, *, as_of: str) -> dict[str, object]:
    """Readiness verdict: hard blockers, scored checks, sheet rows."""
    fixture_readiness_on = parse_date(as_of, field="as_of")
    fixture, fixture_division = repo.fixture_and_division(fixture_id)
    fixture_playing_ids = Repository.fixture_team_ids(fixture)
    team_ids = json_ids(fixture_playing_ids)
    referee = repo.store.query_one("SELECT id FROM official_assignments WHERE fixture_id = ?"
        " AND assignment_role = 'referee' AND status = 'confirmed'", (fixture_id,))
    fixture_counts = _squad_counts(repo, int(fixture_division["season_id"]), team_ids)
    blockers, fixture_suspended_count = _hard_blockers(
        repo, fixture, fixture_division, fixture_playing_ids, team_ids, fixture_counts, referee)
    fixture_facts = _readiness_facts(repo, fixture, fixture_division, fixture_playing_ids,
                             team_ids, fixture_counts, referee, fixture_suspended_count)
    fixture_team_sheets = _sheet_rows(repo, fixture_id, fixture_playing_ids)
    return {"fixture_id": fixture_id, "scheduled_on": str(fixture["scheduled_on"]),
            "ready": not blockers, "blockers": blockers, "team_sheets": fixture_team_sheets,
            "sheets_locked": sum(1 for fixture_row in fixture_team_sheets
                                 if fixture_row["sheet_status"] == "locked"),
            **_score_block(fixture_facts, fixture, fixture_readiness_on)}


@atomic("confirm_fixture")
def confirm_fixture(repo: Repository, fixture_id: int, *, as_of: str, actor: str, at: str) -> Row:
    """Confirm only when readiness is clear; blockers refuse together."""
    fixture = repo.get("fixture", fixture_id)
    require_status(fixture, ("scheduled",), "fixture_not_scheduled", "fixture")
    confirm_readiness = fixture_readiness(repo, fixture_id, as_of=as_of)
    blockers = confirm_readiness["blockers"]
    if isinstance(blockers, list) and blockers:
        raise RefusalError("fixture_not_ready", "; ".join(str(blocker) for blocker in blockers),
        )
    return repo.domain_transition("fixture", fixture_id, "confirmed", actor, at)


@atomic("report_incident")
def report_incident(repo: Repository, fixture_id: int | None = None, *, severity: str,
    description: str, reported_by: str, occurred_on: str, reported_at: str,
    actor: str, at: str, safeguarding: bool = False,
    match_stopped: bool = False, venue_id: int | None = None) -> dict[str, object]:
    """Record a matchday incident and return it with its triage deadlines.

    The venue defaults to the fixture venue; naming a different venue for
    a fixture incident refuses, as does an occurrence after the report.
    """
    if not description.strip():
        raise InputError("incident_description_required", "incident description must not be blank")
    if not reported_by.strip():
        raise InputError("incident_reporter_required", "incident reported_by must not be blank")
    report_occurred = parse_date(occurred_on, field="occurred_on")
    reported = parse_moment(reported_at, field="reported_at")
    if report_occurred > reported.date():
        raise RefusalError("incident_occurred_after_report",
                           f"occurred {report_occurred} after report {reported.date()}")
    report_follow_up = incident_follow_up(severity, reported, safeguarding=safeguarding,
                                   match_stopped=match_stopped)
    if fixture_id is not None:
        report_fixture = repo.get("fixture", fixture_id)
        report_fixture_venue = report_fixture["venue_id"]
        if venue_id is not None and report_fixture_venue is not None \
                and venue_id != int(report_fixture_venue):
            raise RefusalError("incident_venue_mismatch", "incident venue is not the fixture venue")
        if venue_id is None and report_fixture_venue is not None:
            venue_id = int(report_fixture_venue)
    incident = repo.create("incident", {"fixture_id": fixture_id, "venue_id": venue_id,
        "occurred_on": report_occurred.isoformat(), "severity": severity,
        "description": description.strip(), "reported_by": reported_by.strip(),
    }, actor=actor, at=at, status="reported")
    triage = report_follow_up.triage
    return {**incident, "effective_severity": triage.severity,
            "acknowledge_by": triage.acknowledge_by.isoformat(),
            "resolve_by": triage.resolve_by.isoformat(), "escalate_to": triage.escalate_to,
            "follow_up_actions": list(report_follow_up.actions)}
