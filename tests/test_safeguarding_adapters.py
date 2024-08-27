"""Safeguarding adapter verbs: closure and referral over incidents."""

def _incident(repo, *, severity: str = "serious",
              status: str = "investigating") -> dict:
    from tests.factories import ACTOR, AT

    return repo.create("incident", {
        "occurred_on": "2026-09-01", "severity": severity,
        "description": "concern raised", "reported_by": "coach"},
        actor=ACTOR, at=AT, status=status)


def test_closure_check_serious_missing_items(repo) -> None:
    from seasonline.safeguarding_adapters import incident_closure_check

    incident = _incident(repo)
    board = incident_closure_check(
        repo, int(incident["id"]), as_of="2026-09-20",
        category="physical_harm", actions_complete=True,
        review_held=True, reporter_informed=True)
    assert board["effective_severity"] == "high"
    assert board["days_open"] == 19
    assert board["minimum_days"] == 14
    assert board["ready"] is False
    assert board["missing"] == ["referral_made", "risk_assessed",
                                "support_plan"]
    # subject_informed is not required for physical harm
    assert "subject_informed" not in board["required"]


def test_closure_check_ready_and_early(repo) -> None:
    from seasonline.errors import RefusalError
    from seasonline.safeguarding_adapters import incident_closure_check
    from tests.factories import refused

    minor = _incident(repo, severity="minor", status="reported")
    flags = {"actions_complete": True, "review_held": True,
             "reporter_informed": True, "subject_informed": True}
    ready = incident_closure_check(repo, int(minor["id"]),
                                   as_of="2026-09-02", **flags)
    assert ready["ready"] is True
    assert ready["missing"] == []
    serious = _incident(repo)
    early = incident_closure_check(
        repo, int(serious["id"]), as_of="2026-09-05",
        referral_made=True, risk_assessed=True, support_plan=True,
        **flags)
    assert early["early"] is True
    assert early["missing"] == ["minimum_open_period:4/14"]
    with refused("incident_before_occurrence", RefusalError):
        incident_closure_check(repo, int(minor["id"]), as_of="2026-08-01")


def test_referral_escalation_climbs_on_silence_and_deadline(repo) -> None:
    from seasonline.safeguarding_adapters import (
        incident_referral_escalation,
    )

    incident = _incident(repo)  # serious, occurred 2026-09-01
    board = incident_referral_escalation(
        repo, int(incident["id"]), as_of="2026-09-20")
    assert board["effective_severity"] == "high"
    assert board["days_waiting"] == 19
    assert board["missed_deadline"] is True
    assert board["from_rung"] == "club_welfare_officer"
    assert board["moved"] is True
    assert "deadline_missed" in board["reasons"]
    assert any(reason.startswith("silence_over_limit")
               for reason in board["reasons"])


def test_referral_escalation_danger_and_closed(repo) -> None:
    from seasonline.errors import RefusalError
    from seasonline.safeguarding_adapters import (
        incident_referral_escalation,
    )
    from tests.factories import refused

    incident = _incident(repo, severity="minor", status="reported")
    danger = incident_referral_escalation(
        repo, int(incident["id"]), as_of="2026-09-02",
        immediate_danger=True)
    assert danger["to_rung"] == "emergency_services"
    assert danger["at_top"] is True
    assert danger["reasons"] == ["immediate_danger"]
    closed = _incident(repo, status="closed")
    with refused("referral_incident_closed", RefusalError):
        incident_referral_escalation(repo, int(closed["id"]),
                                     as_of="2026-09-20")


def test_closure_queue_orders_serious_first(repo) -> None:
    from seasonline.safeguarding_adapters import incident_closure_queue

    minor = _incident(repo, severity="minor", status="reported")
    serious = _incident(repo)
    _incident(repo, status="closed")
    board = incident_closure_queue(repo, as_of="2026-09-20")
    assert board["open_incidents"] == 2
    assert [line["incident_id"] for line in board["queue"]] == [
        int(serious["id"]), int(minor["id"])]
    assert board["ready"] == []
    assert board["queue"][0]["missing"]
    empty = incident_closure_queue(repo, as_of="2026-08-01")
    assert empty["open_incidents"] == 0
    assert empty["queue"] == []


def test_escalation_queue_climbing_first(repo) -> None:
    from seasonline.safeguarding_adapters import incident_escalation_queue

    minor = _incident(repo, severity="minor", status="reported")
    serious = _incident(repo)
    board = incident_escalation_queue(repo, as_of="2026-09-20")
    assert board["open_incidents"] == 2
    assert board["queue"][0]["incident_id"] == int(serious["id"])
    assert board["queue"][0]["moved"] is True
    assert int(serious["id"]) in board["climbing"]
    assert board["queue"][1]["incident_id"] == int(minor["id"])
    # Same reporter: each incident sees the other as earlier.
    assert board["queue"][0]["repeat_concern"] is True
