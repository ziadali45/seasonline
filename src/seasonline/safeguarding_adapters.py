"""Live adapter binding safeguarding boards to stored incidents.

Incidents store severity, reporter, venue and dates but no
concern category, so the board judges every incident under one
operator-declared category and says so in its output -- the
timetable is a lens the safeguarding lead chooses, never a
category invented from the description text.  One batched query
however many incidents; nothing here writes.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.matchday_incidents import STORED_SEVERITIES
from seasonline.repository import Repository
from seasonline.safeguarding import ConcernCase, concern_ageing
from seasonline.safeguarding_patterns import (
    ConcernRecord,
    anonymised_aggregate,
    repeat_patterns,
)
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
        judged_severity = STORED_SEVERITIES[str(incident_row["severity"])]
        concern_cases.append(ConcernCase(
            case_id=int(incident_row["id"]), case_category=category,
            case_severity=judged_severity, case_reported_on=occurred_on,
            case_status=_STATUS_MAP[str(incident_row["status"])],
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
