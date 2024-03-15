"""Pure reinstatement verdict: exact blockers, waivers, property."""

import random

from seasonline.eligibility_followthrough import (
    REINSTATABLE_STATUSES,
    assess_reinstatement,
)
from seasonline.errors import InputError
from tests.factories import assert_refusals

CLEAR = {
    "status": "released", "reinstated_on": "2026-11-02",
    "season_ends_on": "2027-05-31", "finding_codes": (),
    "shirt_taken_by": None, "youth_division": False,
    "consent_recorded": False, "duplicate_active": False,
}


def test_clear_reinstatement_eligible_from_return_date() -> None:
    verdict = assess_reinstatement(**CLEAR)
    assert verdict.ok
    assert verdict.eligible_from == "2026-11-02"
    assert verdict.waived_codes == ()
    assert verdict.blockers == ()


def test_closed_window_waived_but_other_findings_block() -> None:
    waived_only = assess_reinstatement(
        **{**CLEAR, "finding_codes": ("registration_closed",)})
    assert waived_only.ok
    assert waived_only.waived_codes == ("registration_closed",)
    blocked = assess_reinstatement(**{**CLEAR, "finding_codes": (
        "registration_closed", "player_suspended", "roster_full")})
    assert blocked.blockers == ("player_suspended", "roster_full")
    assert blocked.waived_codes == ("registration_closed",)
    assert blocked.eligible_from is None


def test_every_blocker_named_in_fixed_order() -> None:
    verdict = assess_reinstatement(**{
        **CLEAR, "status": "approved", "reinstated_on": "2027-06-01",
        "finding_codes": ("age_above_maximum",), "shirt_taken_by": 77,
        "youth_division": True, "duplicate_active": True})
    assert verdict.blockers == (
        "status_not_reinstatable:approved",
        "after_season_end:2027-06-01>2027-05-31",
        "age_above_maximum", "duplicate_active_registration",
        "shirt_taken:77", "consent_missing")
    assert verdict.first_blocker() == "status_not_reinstatable:approved"
    assert verdict.blocker_count() == 6


def test_reinstatable_statuses_and_season_end_boundary() -> None:
    for reinstatable in REINSTATABLE_STATUSES:
        boundary = assess_reinstatement(**{
            **CLEAR, "status": reinstatable, "reinstated_on": "2027-05-31"})
        assert boundary.ok, reinstatable
        assert boundary.eligible_from == "2027-05-31"
    for live_status in ("pending", "approved", "transferred"):
        refused_status = assess_reinstatement(
            **{**CLEAR, "status": live_status})
        assert refused_status.blockers == (
            f"status_not_reinstatable:{live_status}",)


def test_reinstatement_input_refusals() -> None:
    assert_refusals([
        ("reinstatement_status",
         lambda: assess_reinstatement(**{**CLEAR, "status": "vanished"})),
        ("date_format",
         lambda: assess_reinstatement(**{**CLEAR, "reinstated_on": "02/11/2026"})),
        ("date_invalid",
         lambda: assess_reinstatement(**{**CLEAR, "season_ends_on": "2027-02-30"})),
    ], InputError)


def test_reinstatement_ok_exactly_when_no_blocker_applies() -> None:
    rng = random.Random(20261102)
    statuses = ("pending", "approved", "rejected", "transferred",
                "released", "expired")
    finding_pool = ("registration_closed", "player_suspended",
                    "roster_full", "already_registered")
    for _trial in range(300):
        chosen_status = rng.choice(statuses)
        chosen_findings = tuple(
            code for code in finding_pool if rng.random() < 0.4)
        shirt_holder = rng.choice((None, None, 41))
        youth = rng.random() < 0.5
        consent = rng.random() < 0.5
        duplicate = rng.random() < 0.3
        late_return = rng.random() < 0.3
        verdict = assess_reinstatement(
            status=chosen_status,
            reinstated_on="2027-06-15" if late_return else "2026-11-02",
            season_ends_on="2027-05-31", finding_codes=chosen_findings,
            shirt_taken_by=shirt_holder, youth_division=youth,
            consent_recorded=consent, duplicate_active=duplicate)
        expected_clear = (
            chosen_status in REINSTATABLE_STATUSES and not late_return
            and all(code == "registration_closed" for code in chosen_findings)
            and shirt_holder is None and not duplicate
            and (consent or not youth))
        assert verdict.ok is expected_clear
        assert (verdict.eligible_from is not None) is expected_clear
