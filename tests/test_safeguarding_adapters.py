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


def test_closure_check_category_floor_raises_minor(repo) -> None:
    from seasonline.safeguarding_adapters import incident_closure_check

    floored = _incident(repo, severity="minor", status="reported")
    neglect_board = incident_closure_check(
        repo, int(floored["id"]), as_of="2026-09-05", category="neglect",
        actions_complete=True, review_held=True,
        reporter_informed=True, subject_informed=True)
    assert neglect_board["stored_severity"] == "minor"
    assert neglect_board["effective_severity"] == "medium"
    assert neglect_board["floor_applied"] is True
    assert neglect_board["minimum_days"] == 7
    assert neglect_board["days_open"] == 4
    assert neglect_board["early"] is True
    assert neglect_board["missing"] == ["minimum_open_period:4/7"]
    assert neglect_board["declared"]["subject_informed"] is True
    settled_board = incident_closure_check(
        repo, int(floored["id"]), as_of="2026-09-08", category="neglect",
        subject_informed=True, actions_complete=True,
        review_held=True, reporter_informed=True)
    assert settled_board["days_open"] == 7
    assert settled_board["early"] is False
    assert settled_board["ready"] is True
    assert settled_board["missing"] == []


def test_closure_check_already_closed_names_blocker(repo) -> None:
    from seasonline.safeguarding_adapters import incident_closure_check

    shut = _incident(repo, severity="minor", status="closed")
    shut_board = incident_closure_check(
        repo, int(shut["id"]), as_of="2026-10-01",
        review_held=True, reporter_informed=True,
        subject_informed=True, actions_complete=True)
    assert shut_board["status"] == "closed"
    assert shut_board["ready"] is False
    assert shut_board["missing"] == ["already_closed"]
    assert shut_board["required"] == ["actions_complete", "review_held",
                                      "reporter_informed",
                                      "subject_informed"]


def test_referral_escalation_conflict_skips_one_rung(repo) -> None:
    from seasonline.safeguarding_adapters import (
        incident_referral_escalation,
    )

    conflicted = _incident(repo, severity="moderate", status="reported")
    conflict_board = incident_referral_escalation(
        repo, int(conflicted["id"]), as_of="2026-09-03",
        conflict_of_interest=True, immediate_danger=False)
    assert conflict_board["effective_severity"] == "medium"
    assert conflict_board["days_waiting"] == 2
    assert conflict_board["missed_deadline"] is False
    assert conflict_board["from_rung"] == "club_welfare_officer"
    assert conflict_board["to_rung"] == "league_safeguarding_lead"
    assert conflict_board["moved"] is True
    assert conflict_board["reasons"] == ["conflict_of_interest"]
    assert conflict_board["response_by"] == "2026-09-06"
    assert conflict_board["at_top"] is False
    assert conflict_board["declared"] == {"conflict_of_interest": True,
                                          "immediate_danger": False}
    calm_board = incident_referral_escalation(
        repo, int(conflicted["id"]), as_of="2026-09-03")
    assert calm_board["moved"] is False
    assert calm_board["to_rung"] == "club_welfare_officer"
    assert calm_board["reasons"] == []
    assert calm_board["response_by"] == "2026-09-10"


def test_escalation_queue_category_lens_and_top(repo) -> None:
    from seasonline.safeguarding_adapters import incident_escalation_queue

    minor_case = _incident(repo, severity="minor", status="reported")
    serious_case = _incident(repo)
    harm_queue = incident_escalation_queue(
        repo, as_of="2026-09-20", category="physical_harm")
    assert harm_queue["category"] == "physical_harm"
    assert harm_queue["open_incidents"] == 2
    harm_lines = {line["incident_id"]: line for line in harm_queue["queue"]}
    assert harm_lines[int(minor_case["id"])]["effective_severity"] == "high"
    assert harm_lines[int(serious_case["id"])]["effective_severity"] == "high"
    assert harm_lines[int(serious_case["id"])]["missed_deadline"] is True
    assert harm_lines[int(serious_case["id"])]["referral_by"] == "2026-09-03"
    assert int(serious_case["id"]) in harm_queue["climbing"]
    assert harm_queue["current_rung"] == "club_welfare_officer"
    top_queue = incident_escalation_queue(
        repo, as_of="2026-09-20", current_rung="emergency_services")
    assert top_queue["at_top"] == [int(serious_case["id"]),
                                   int(minor_case["id"])] or \
        set(top_queue["at_top"]) == {int(serious_case["id"]),
                                     int(minor_case["id"])}


def test_closure_queue_early_list_and_reporter(repo) -> None:
    from seasonline.safeguarding_adapters import incident_closure_queue

    fresh_case = _incident(repo)
    aged_case = _incident(repo, severity="minor", status="reported")
    queue_board = incident_closure_queue(repo, as_of="2026-09-05")
    assert queue_board["open_incidents"] == 2
    assert queue_board["early"] == [int(fresh_case["id"])]
    assert queue_board["ready"] == []
    queue_lines = {line["incident_id"]: line for line in queue_board["queue"]}
    assert queue_lines[int(fresh_case["id"])]["reported_by"] == "coach"
    assert queue_lines[int(fresh_case["id"])]["days_open"] == 4
    assert queue_lines[int(aged_case["id"])]["minimum_days"] == 0
    assert queue_lines[int(aged_case["id"])]["early"] is False
    assert "actions_complete" in queue_lines[int(aged_case["id"])]["missing"]
