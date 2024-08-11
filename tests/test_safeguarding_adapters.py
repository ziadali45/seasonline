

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
    with refused("closure_before_occurrence", RefusalError):
        incident_closure_check(repo, int(minor["id"]), as_of="2026-08-01")
