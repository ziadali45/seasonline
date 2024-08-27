"""Live adapter binding safeguarding boards to stored incidents.

Incidents store severity, reporter, venue and dates but no
concern category, so the board judges every incident under one
operator-declared category and says so in its output -- the
timetable is a lens the safeguarding lead chooses, never a
category invented from the description text.  One batched query
however many incidents; nothing here writes.
"""

from __future__ import annotations

from datetime import date

from seasonline.errors import RefusalError
from seasonline.matchday_incidents import STORED_SEVERITIES
from seasonline.repository import Repository
from seasonline.safeguarding import (
    ClosureFacts,
    ConcernCase,
    closure_checklist,
    concern_ageing,
    referral_escalation,
    triage_concern,
)
from seasonline.safeguarding_patterns import (
    ConcernRecord,
    anonymised_aggregate,
    repeat_patterns,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

ConcernBoard = dict[str, object]

_STATUS_MAP = {"reported": "reported", "investigating": "investigating",
               "resolved": "closed", "closed": "closed"}


def incident_concern_board(repo: Repository, *, as_of: str,
                           category: str = "other",
                           window_days: int = 180,
                           threshold: int = 3,
                           minimum_cell: int = 5) -> ConcernBoard:
    """Ageing, repeat patterns and anonymised aggregate in one board.

    Pattern keys are the reporter (person) and the venue; team
    patterns need a subject side the incident row does not name,
    so that dimension stays blank rather than blaming the home
    side by default.  Last action reads as the occurrence date,
    the only incident date stored.
    """
    board_day = parse_date(as_of, field="as_of")
    incident_rows = repo.store.query(
        "SELECT i.id, i.occurred_on, i.severity, i.status,"
        " i.reported_by, v.name AS venue_name FROM incidents i"
        " LEFT JOIN venues v ON v.id = i.venue_id"
        " WHERE i.occurred_on <= ? ORDER BY i.occurred_on, i.id",
        (board_day.isoformat(),))
    if not incident_rows:
        raise RefusalError("concern_board_no_incidents",
                           f"no incidents on or before {as_of} to judge")
    concern_cases: list[ConcernCase] = []
    concern_records: list[ConcernRecord] = []
    for incident_row in incident_rows:
        occurred_on = parse_date(str(incident_row["occurred_on"]),
                                 field="occurred_on")
        judged_severity = _judged_severity(incident_row)
        concern_cases.append(ConcernCase(
            case_id=int(incident_row["id"]), case_category=category,
            case_severity=judged_severity, case_reported_on=occurred_on,
            case_status=_concern_status(incident_row),
            case_last_action_on=occurred_on))
        concern_records.append(ConcernRecord(
            record_case_id=int(incident_row["id"]),
            record_person=str(incident_row["reported_by"] or ""),
            record_venue=str(incident_row["venue_name"] or ""),
            record_team="", record_category=category,
            record_severity=judged_severity,
            record_reported_on=occurred_on))
    ageing = concern_ageing(concern_cases, as_of=board_day)
    patterns = repeat_patterns(concern_records, as_of=board_day,
                               window_days=window_days,
                               threshold=threshold)
    aggregate = anonymised_aggregate(concern_records,
                                     minimum_cell=minimum_cell)
    return {
        "as_of": as_of, "category": category,
        "incidents": len(incident_rows),
        "open": ageing.ageing_open, "overdue": ageing.ageing_overdue,
        "stale": ageing.ageing_stale,
        "overdue_basis_points": ageing.ageing_overdue_bp,
        "oldest_open_days": ageing.ageing_oldest_open_days,
        "ageing": [{"incident_id": line.age_case_id,
                    "age_days": line.age_days, "bucket": line.age_bucket,
                    "overdue_steps": list(line.age_overdue_steps),
                    "days_since_action": line.age_days_since_action,
                    "stale": line.age_stale}
                   for line in ageing.ageing_lines],
        "patterns": [{"dimension": line.pattern_dimension,
                      "key": line.pattern_key,
                      "concerns": line.pattern_concerns,
                      "first_on": line.pattern_first_on.isoformat(),
                      "latest_on": line.pattern_latest_on.isoformat(),
                      "span_days": line.pattern_span_days,
                      "worst_severity": line.pattern_worst_severity,
                      "level": line.pattern_level}
                     for line in patterns.pattern_lines],
        "aggregate": {
            "total": aggregate.aggregate_total,
            "published": aggregate.aggregate_published,
            "suppressed_cells": aggregate.aggregate_suppressed_cells,
            "suppressed_concerns": aggregate.aggregate_suppressed_concerns,
            "cells": [{"category": cell.cell_category,
                       "severity": cell.cell_severity,
                       "concerns": cell.cell_concerns,
                       "suppressed": cell.cell_suppressed,
                       "share_basis_points": cell.cell_share_bp}
                      for cell in aggregate.aggregate_cells
                      if cell.cell_concerns or cell.cell_suppressed]},
    }


def _judged_severity(incident_row: Row) -> str:
    """Stored incident severity on the concern scale."""
    return STORED_SEVERITIES[str(incident_row["severity"])]


def _concern_status(incident_row: Row) -> str:
    """Stored incident status on the concern status scale."""
    return _STATUS_MAP[str(incident_row["status"])]


def incident_closure_check(repo: Repository, incident_id: int, *,
                           as_of: str, category: str = "other",
                           referral_made: bool = False,
                           risk_assessed: bool = False,
                           support_plan: bool = False,
                           reporter_informed: bool = False,
                           subject_informed: bool = False,
                           actions_complete: bool = False,
                           review_held: bool = False) -> ConcernBoard:
    """Closure checklist verdict for one stored incident.

    Severity is the effective severity under the declared
    category -- a harm category floor raises it before the
    checklist judges minimum open days and required items, so
    a calmly reported serious concern cannot close on the
    paperwork a minor one needs.  Checklist facts the incident
    row does not store are operator-declared flags, named in
    the output beside the verdict they produced.  Nothing
    closes here; the verdict is read before anyone resolves.
    """
    incident, occurred_on, reading_day = _incident_at(
        repo, incident_id, as_of)
    declared = {"referral_made": referral_made,
                "risk_assessed": risk_assessed,
                "support_plan": support_plan,
                "reporter_informed": reporter_informed,
                "subject_informed": subject_informed,
                "actions_complete": actions_complete,
                "review_held": review_held}
    return {"incident_id": incident_id, "as_of": as_of,
            "category": category,
            **_closure_line(incident, occurred_on, reading_day,
                            category, declared),
            "declared": declared}


def _closure_line(incident: Row, occurred_on: date, reading_day: date,
                  category: str,
                  declared: dict[str, bool]) -> dict[str, object]:
    """Closure verdict fields for one incident row.

    Effective severity under the declared category judges the
    checklist, so a harm floor raises the minimum open days
    and required items before any paperwork is counted.
    """
    triage = triage_concern(category, _judged_severity(incident),
                            reported_on=occurred_on)
    facts = ClosureFacts(
        closure_category=category,
        closure_severity=triage.concern_effective_severity,
        closure_status=_concern_status(incident),
        closure_referral_made=declared["referral_made"],
        closure_risk_assessed=declared["risk_assessed"],
        closure_support_plan=declared["support_plan"],
        closure_reporter_informed=declared["reporter_informed"],
        closure_subject_informed=declared["subject_informed"],
        closure_actions_complete=declared["actions_complete"],
        closure_review_held=declared["review_held"],
        closure_days_open=(reading_day - occurred_on).days)
    verdict = closure_checklist(facts)
    return {"stored_severity": incident["severity"],
            "effective_severity": triage.concern_effective_severity,
            "floor_applied": triage.concern_floor_applied,
            "status": _concern_status(incident),
            "days_open": facts.closure_days_open,
            "minimum_days": verdict.closure_minimum_days,
            "early": verdict.closure_early,
            "ready": verdict.closure_ready,
            "missing": list(verdict.closure_missing),
            "required": list(verdict.closure_required)}



def _open_incidents(repo: Repository, reading_day: date) -> list[Row]:
    """Open incidents on or before the reading date, oldest first."""
    return repo.store.query(
        "SELECT * FROM incidents WHERE status IN"
        " ('reported', 'investigating') AND occurred_on <= ?"
        " ORDER BY occurred_on, id", (reading_day.isoformat(),))


def incident_closure_queue(repo: Repository, *, as_of: str,
                           category: str = "other") -> ConcernBoard:
    """Closure verdicts for every open incident at ``as_of``.

    Stored facts alone judge the queue -- no checklist item is
    declared done -- so the board shows what paperwork each
    open concern still owes before it may close, oldest and
    most serious first.  Incidents after the reading date and
    closed incidents leave the queue; an empty queue is a true
    answer, not a refusal.
    """
    reading_day = parse_date(as_of, field="as_of")
    rows = _open_incidents(repo, reading_day)
    declared = dict.fromkeys(
        ("referral_made", "risk_assessed", "support_plan",
         "reporter_informed", "subject_informed", "actions_complete",
         "review_held"), False)
    lines = []
    for row in rows:
        occurred_on = parse_date(str(row["occurred_on"]),
                                 field="occurred_on")
        lines.append({
            "incident_id": int(row["id"]),
            "reported_by": row["reported_by"],
            **_closure_line(row, occurred_on, reading_day,
                            category, declared)})
    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    lines.sort(key=lambda line: (
        severity_rank[str(line["effective_severity"])],
        -int(str(line["days_open"])), int(str(line["incident_id"]))))
    return {"as_of": as_of, "category": category,
            "open_incidents": len(lines),
            "ready": [line["incident_id"] for line in lines
                      if line["ready"]],
            "early": [line["incident_id"] for line in lines
                      if line["early"]],
            "queue": lines}


def _incident_at(repo: Repository, incident_id: int,
                 as_of: str) -> tuple[Row, date, date]:
    """One incident with its occurrence and reading dates judged.

    A reading date before the incident occurred refuses: no
    safeguarding verdict can be read from before the concern
    existed, however the operator phrases the question.
    """
    incident = repo.get("incident", incident_id)
    reading_day = parse_date(as_of, field="as_of")
    occurred_on = parse_date(str(incident["occurred_on"]),
                             field="occurred_on")
    if reading_day < occurred_on:
        raise RefusalError(
            "incident_before_occurrence",
            f"incident {incident_id} occurred {occurred_on}, "
            f"after the reading date {as_of}")
    return incident, occurred_on, reading_day


def incident_referral_escalation(
        repo: Repository, incident_id: int, *, as_of: str,
        category: str = "other",
        current_rung: str = "club_welfare_officer",
        conflict_of_interest: bool = False,
        immediate_danger: bool = False) -> ConcernBoard:
    """Referral-ladder escalation verdict for one stored incident.

    Days waiting run from occurrence to the reading date; a
    missed deadline is an open incident past its triage
    referral date; a repeat concern is an earlier incident
    from the same reporter.  Conflict and immediate danger are
    operator-declared, named in the output beside the verdict.
    Closed incidents refuse -- escalation is for live concerns.
    """
    incident, occurred_on, reading_day = _incident_at(
        repo, incident_id, as_of)
    if _concern_status(incident) == "closed":
        raise RefusalError(
            "referral_incident_closed",
            f"incident {incident_id} is closed; nothing to escalate")
    earlier = _earlier_from_reporter(repo, incident, reading_day)
    return {"incident_id": incident_id, "as_of": as_of,
            "category": category,
            **_escalation_line(incident, occurred_on, reading_day,
                               category, current_rung, earlier,
                               conflict_of_interest=conflict_of_interest,
                               immediate_danger=immediate_danger),
            "declared": {"conflict_of_interest": conflict_of_interest,
                         "immediate_danger": immediate_danger}}


def _earlier_from_reporter(repo: Repository, incident: Row,
                           reading_day: date) -> int:
    """Earlier incidents from the same reporter, blank never repeats."""
    reporter = str(incident["reported_by"] or "")
    return repo.store.scalar_int(
        "SELECT COUNT(*) FROM incidents WHERE reported_by = ?"
        " AND reported_by != '' AND id != ? AND occurred_on <= ?",
        (reporter, int(incident["id"]), reading_day.isoformat()))


def _escalation_line(incident: Row, occurred_on: date,
                     reading_day: date, category: str,
                     current_rung: str, earlier: int, *,
                     conflict_of_interest: bool = False,
                     immediate_danger: bool = False
                     ) -> dict[str, object]:
    """Referral escalation fields for one incident row."""
    triage = triage_concern(category, _judged_severity(incident),
                            reported_on=occurred_on)
    missed_deadline = (
        _concern_status(incident) in ("reported", "investigating")
        and reading_day > triage.concern_referral_by)
    verdict = referral_escalation(
        current_rung, triage.concern_effective_severity,
        as_of=reading_day,
        days_waiting=(reading_day - occurred_on).days,
        missed_deadline=missed_deadline,
        repeat_concern=earlier > 0,
        conflict_of_interest=conflict_of_interest,
        immediate_danger=immediate_danger)
    return {"effective_severity": triage.concern_effective_severity,
            "referral_by": triage.concern_referral_by.isoformat(),
            "days_waiting": (reading_day - occurred_on).days,
            "missed_deadline": missed_deadline,
            "earlier_from_reporter": earlier,
            "repeat_concern": earlier > 0,
            "from_rung": verdict.escalation_from,
            "to_rung": verdict.escalation_to,
            "moved": verdict.escalation_moved,
            "reasons": list(verdict.escalation_reasons),
            "response_by": verdict.escalation_response_by.isoformat(),
            "at_top": verdict.escalation_at_top}


def incident_escalation_queue(repo: Repository, *, as_of: str,
                              category: str = "other",
                              current_rung: str = "club_welfare_officer"
                              ) -> ConcernBoard:
    """Escalation verdicts for every open incident at ``as_of``.

    Stored facts alone judge the queue -- no conflict or
    danger is declared -- and repeat-reporter counts batch in
    one grouped query.  Incidents that climb sort first, most
    serious and longest waiting at the top, so the queue reads
    in the order a safeguarding lead acts on it.
    """
    reading_day = parse_date(as_of, field="as_of")
    rows = _open_incidents(repo, reading_day)
    reporter_rows = repo.store.query(
        "SELECT reported_by, COUNT(*) AS incidents FROM incidents"
        " WHERE reported_by != '' AND occurred_on <= ?"
        " GROUP BY reported_by", (reading_day.isoformat(),))
    reporter_counts = {str(row["reported_by"]): int(row["incidents"])
                       for row in reporter_rows}
    lines = []
    for row in rows:
        occurred_on = parse_date(str(row["occurred_on"]),
                                 field="occurred_on")
        reporter = str(row["reported_by"] or "")
        earlier = max(reporter_counts.get(reporter, 1) - 1, 0) \
            if reporter else 0
        lines.append({
            "incident_id": int(row["id"]), "reported_by": reporter,
            **_escalation_line(row, occurred_on, reading_day,
                               category, current_rung, earlier)})
    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    lines.sort(key=lambda line: (
        not line["moved"],
        severity_rank[str(line["effective_severity"])],
        -int(str(line["days_waiting"])),
        int(str(line["incident_id"]))))
    return {"as_of": as_of, "category": category,
            "current_rung": current_rung,
            "open_incidents": len(lines),
            "climbing": [line["incident_id"] for line in lines
                         if line["moved"]],
            "at_top": [line["incident_id"] for line in lines
                       if line["at_top"]],
            "queue": lines}

