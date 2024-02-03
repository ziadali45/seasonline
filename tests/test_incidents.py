"""Incident reporting: stored severity triage and follow-up actions."""

from datetime import datetime

import pytest

from seasonline import matchday_planning
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import refused, report_incident

REPORTED = datetime(2026, 9, 5, 16, 40)


@pytest.mark.parametrize(("stored", "effective", "ack", "resolve", "owner"), [
    ("minor", "low", "2026-09-06T16:40:00", "2026-09-12T16:40:00",
     "duty_officer"),
    ("moderate", "medium", "2026-09-05T20:40:00", "2026-09-07T16:40:00",
     "league_manager"),
    ("serious", "high", "2026-09-05T17:40:00", "2026-09-06T04:40:00",
     "operations_lead"),
    ("critical", "critical", "2026-09-05T16:55:00", "2026-09-05T20:40:00",
     "league_director")])
def test_stored_severity_maps_to_triage_deadlines(
        stored: str, effective: str, ack: str, resolve: str,
        owner: str) -> None:
    follow_up = matchday_planning.incident_follow_up(stored, REPORTED)
    assert follow_up.triage.severity == effective
    assert follow_up.triage.acknowledge_by.isoformat() == ack
    assert follow_up.triage.resolve_by.isoformat() == resolve
    assert follow_up.triage.escalate_to == owner

    follow_up = matchday_planning.incident_follow_up(
        "minor", REPORTED, safeguarding=True, match_stopped=True)
    assert follow_up.triage.severity == "critical"
    assert follow_up.actions == (
        "safeguarding_referral", "notify_league_director",
        "collect_statements", "fixture_review", "safety_stand_down")
    with refused("unknown_stored_severity", InputError):
        matchday_planning.incident_follow_up("high", REPORTED)


def test_report_incident_stores_row_and_returns_triage(
        repo: Repository, setup: dict, fixture: dict) -> None:
    outcome = report_incident(repo, fixture)
    assert outcome["status"] == "reported"
    assert outcome["venue_id"] == setup["venue"]["id"]
    assert outcome["effective_severity"] == "high"
    assert outcome["acknowledge_by"] == "2026-09-05T17:40:00"
    assert outcome["follow_up_actions"] == [
        "notify_operations_lead", "collect_statements", "fixture_review"]
    stored = repo.get("incident", int(str(outcome["id"])))
    assert stored["reported_by"] == "Match delegate"

    with refused("incident_description_required", InputError):
        report_incident(repo, fixture, description="  ")
    with refused("incident_reporter_required", InputError):
        report_incident(repo, fixture, reported_by="")
    with refused("incident_occurred_after_report"):
        report_incident(repo, fixture, occurred_on="2026-09-06")
    with refused("moment_format", InputError):
        report_incident(repo, fixture, reported_at="2026-09-05 16:40")
    with refused("incident_venue_mismatch"):
        report_incident(repo, fixture, venue_id=int(setup["venue"]["id"]) + 9)
    standalone = report_incident(repo, None, severity="minor",
                                 description="Lost property")
    assert standalone["fixture_id"] is None
    assert standalone["effective_severity"] == "low"
