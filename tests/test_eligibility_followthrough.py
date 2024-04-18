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
    clear_verdict = assess_reinstatement(**CLEAR)
    assert clear_verdict.ok
    assert clear_verdict.eligible_from == "2026-11-02"
    assert clear_verdict.waived_codes == ()
    assert clear_verdict.blockers == ()


def test_closed_window_waived_but_other_findings_block() -> None:
    waived_only = assess_reinstatement(
        **{**CLEAR, "finding_codes": ("registration_closed",)})
    assert waived_only.ok
    assert waived_only.waived_codes == ("registration_closed",)
    suspended_verdict = assess_reinstatement(**{**CLEAR, "finding_codes": (
        "registration_closed", "player_suspended", "roster_full")})
    assert suspended_verdict.blockers == ("player_suspended", "roster_full")
    assert suspended_verdict.waived_codes == ("registration_closed",)
    assert suspended_verdict.eligible_from is None


def test_every_blocker_named_in_fixed_order() -> None:
    blocked_verdict = assess_reinstatement(**{
        **CLEAR, "status": "approved", "reinstated_on": "2027-06-01",
        "finding_codes": ("age_above_maximum",), "shirt_taken_by": 77,
        "youth_division": True, "duplicate_active": True})
    assert blocked_verdict.blockers == (
        "status_not_reinstatable:approved",
        "after_season_end:2027-06-01>2027-05-31",
        "age_above_maximum", "duplicate_active_registration",
        "shirt_taken:77", "consent_missing")
    assert blocked_verdict.first_blocker() == "status_not_reinstatable:approved"
    assert blocked_verdict.blocker_count() == 6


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


def _released_registration(repo, setup, name="Returning Player", **kwargs):
    from tests.factories import make_player, register_for, release_player

    alpha_team = setup["teams"][0]
    returning = make_player(repo, name)
    registration = register_for(repo, returning, alpha_team, **kwargs)
    release_player(repo, registration, "moved away")
    return returning, registration


def test_reinstate_released_registration_after_window_closed(
        repo, setup) -> None:
    from seasonline.eligibility_followthrough import reinstate_registration
    from tests.factories import ACTOR, AT

    _player, registration = _released_registration(repo, setup)
    reinstate_outcome = reinstate_registration(
        repo, int(registration["id"]), reinstated_on="2026-11-02",
        reason="returned to the area", actor=ACTOR, at=AT)
    assert reinstate_outcome["registration"]["status"] == "approved"
    assert reinstate_outcome["eligible_from"] == "2026-11-02"
    assert reinstate_outcome["waived_codes"] == ["registration_closed"]
    stored = repo.get("registration", int(registration["id"]))
    assert stored["eligible_from"] == "2026-11-02"
    audit_actions = [row["action"] for row in repo.store.query(
        "SELECT action FROM audit_log WHERE entity = 'registration'"
        " AND entity_id = ? ORDER BY id", (int(registration["id"]),))]
    assert audit_actions[-1] == "transition"


def test_reinstate_refusals_name_every_blocker(repo, setup) -> None:
    from seasonline.eligibility_followthrough import reinstate_registration
    from tests.factories import ACTOR, AT, make_player, refused, register_for

    _player, registration = _released_registration(
        repo, setup, "Shirt Returner", shirt_number=9)
    register_for(repo, make_player(repo, "Shirt Holder"),
                 setup["teams"][0], shirt_number=9)
    with refused("reinstatement_blocked", message="shirt_taken"):
        reinstate_registration(
            repo, int(registration["id"]), reinstated_on="2026-11-02",
            reason="back", actor=ACTOR, at=AT)
    with refused("reinstatement_blocked", message="after_season_end"):
        reinstate_registration(
            repo, int(registration["id"]), reinstated_on="2027-06-01",
            reason="back", actor=ACTOR, at=AT)
    assert repo.get("registration", int(registration["id"]))["status"] == (
        "released")


def test_reinstate_through_cli_supervisor_only( repo, setup, db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json

    _player, registration = _released_registration(repo, setup, "Cli Returner")
    reinstate_args = ("registration", "reinstate", "--registration-id",
                      str(registration["id"]), "--reinstated-on", "2026-11-02",
                      "--reason", "returned")
    reinstate_operator_err = cli_fails(capsys, str(db_path), 1, *reinstate_args,
                             role="operator")
    assert "role_forbidden" in reinstate_operator_err
    outcome = cli_json(capsys, str(db_path), *reinstate_args)
    assert outcome["registration"]["status"] == "approved"
    assert outcome["waived_codes"] == ["registration_closed"]
    again_err = cli_fails(capsys, str(db_path), 1, *reinstate_args)
    assert "status_not_reinstatable:approved" in again_err


COMPLETION = {
    "status": "valid", "clearance_type": "restricted",
    "cleared_on": "2026-09-01", "expires_on": "2027-03-01",
    "completed_on": "2026-11-15", "provider": "Dr Hart",
}


def test_clearance_completion_keeps_original_expiry() -> None:
    from seasonline.eligibility_followthrough import (
        assess_clearance_completion,
    )

    kept_expiry_verdict = assess_clearance_completion(**COMPLETION)
    assert kept_expiry_verdict.ok
    assert kept_expiry_verdict.successor_expires_on == "2027-03-01"
    assert kept_expiry_verdict.completed_on == "2026-11-15"
    return_to_play = assess_clearance_completion(
        **{**COMPLETION, "clearance_type": "return-to-play"})
    assert return_to_play.ok


def test_clearance_completion_blockers_in_order() -> None:
    from seasonline.eligibility_followthrough import (
        assess_clearance_completion,
    )

    completion_verdict = assess_clearance_completion(**{
        **COMPLETION, "status": "revoked", "clearance_type": "full",
        "completed_on": "2026-08-01", "provider": "  "})
    assert completion_verdict.blockers == (
        "clearance_not_valid:revoked", "clearance_already_full:full",
        "completed_before_cleared:2026-08-01<2026-09-01",
        "provider_required")
    assert completion_verdict.successor_expires_on is None
    on_expiry = assess_clearance_completion(
        **{**COMPLETION, "completed_on": "2027-03-01"})
    assert on_expiry.blockers == (
        "completed_at_or_after_expiry:2027-03-01>=2027-03-01",)
    day_before = assess_clearance_completion(
        **{**COMPLETION, "completed_on": "2027-02-28"})
    assert day_before.ok


def test_clearance_expiry_plan_inclusive_boundary() -> None:
    from seasonline.eligibility_followthrough import plan_clearance_expiry

    boundary_plan = plan_clearance_expiry([
        (5, "valid", "2026-11-01"), (2, "valid", "2026-10-31"),
        (9, "valid", "2027-03-01"), (4, "expired", "2026-01-01"),
        (7, "revoked", "2026-01-01"), (3, "valid", "2026-09-15"),
    ], as_of="2026-11-01")
    assert boundary_plan.expire_ids == (2, 3)
    assert boundary_plan.still_valid_ids == (5, 9)
    assert (boundary_plan.already_expired_count, boundary_plan.revoked_count) == (1, 1)
    assert boundary_plan.as_of == "2026-11-01"
    vacant_plan = plan_clearance_expiry([], as_of="2026-11-01")
    assert vacant_plan.expire_ids == ()
    assert vacant_plan.still_valid_ids == ()


def test_clearance_expiry_plan_idempotent_property() -> None:
    from seasonline.eligibility_followthrough import plan_clearance_expiry

    rng = random.Random(20261101)
    for _trial in range(200):
        rows = [(index + 1, rng.choice(("valid", "expired", "revoked")),
                 f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}")
                for index in range(rng.randint(0, 12))]
        initial_plan = plan_clearance_expiry(rows, as_of="2026-11-01")
        swept_rows = [(row_id, "expired" if row_id in initial_plan.expire_ids
                       else status, expires)
                      for row_id, status, expires in rows]
        second_plan = plan_clearance_expiry(swept_rows, as_of="2026-11-01")
        assert second_plan.expire_ids == ()
        assert second_plan.still_valid_ids == initial_plan.still_valid_ids


def test_complete_clearance_successor_covers_remaining_window(
        repo, setup) -> None:
    from seasonline.domain_compliance import clearance_on
    from seasonline.eligibility_followthrough import complete_clearance
    from tests.factories import ACTOR, AT, make_registered_player, record_clearance

    player = make_registered_player(repo, "Restricted Player", setup["teams"][0])
    restricted = record_clearance(
        repo, player, clearance_type="restricted",
        restrictions="no heading", expires_on="2027-03-01")
    completion_outcome = complete_clearance(
        repo, int(restricted["id"]), completed_on="2026-11-15",
        provider="Dr Hart", actor=ACTOR, at=AT)
    assert completion_outcome["completed"]["status"] == "expired"
    assert completion_outcome["successor"]["clearance_type"] == "full"
    assert completion_outcome["successor"]["restrictions"] is None
    assert completion_outcome["successor_expires_on"] == "2027-03-01"
    covering = clearance_on(repo, int(player["id"]), on="2026-12-01")
    assert covering is not None
    assert int(covering["id"]) == int(completion_outcome["successor"]["id"])


def test_complete_clearance_refusals(repo, setup) -> None:
    from seasonline.eligibility_followthrough import complete_clearance
    from tests.factories import ACTOR, AT, make_player, record_clearance, refused

    full_player = make_player(repo, "Full Player")
    full = record_clearance(repo, full_player)
    with refused("clearance_completion_blocked",
                 message="clearance_already_full:full"):
        complete_clearance(repo, int(full["id"]), completed_on="2026-11-15",
                           provider="Dr Hart", actor=ACTOR, at=AT)
    restricted_player = make_player(repo, "Anonymous Completion")
    restricted = record_clearance(
        repo, restricted_player, clearance_type="return-to-play")
    with refused("clearance_completion_blocked", message="provider_required"):
        complete_clearance(repo, int(restricted["id"]),
                           completed_on="2026-11-15", provider=" ", actor=ACTOR, at=AT)
    assert repo.get("medical-clearance", int(restricted["id"]))["status"] == (
        "valid")


def test_expiry_sweep_through_cli_and_idempotent( repo, setup, db_path, capsys) -> None:
    from tests.factories import (
        cli_json,
        make_registered_player,
        record_clearance,
    )

    expiring = make_registered_player(repo, "Expiring Player", setup["teams"][0])
    record_clearance(repo, expiring, cleared_on="2026-01-01",
                     expires_on="2026-10-31")
    covered = make_registered_player(repo, "Covered Player", setup["teams"][0])
    record_clearance(repo, covered, expires_on="2027-08-01")
    first_sweep = cli_json(capsys, str(db_path), "clearance", "expiry-sweep",
                     "--as-of", "2026-11-01")
    assert first_sweep["expired_count"] == 1
    assert first_sweep["still_valid_count"] == 1
    assert [row["full_name"] for row in first_sweep["uncovered_players"]] == [
        "Expiring Player"]
    repeat_sweep = cli_json(capsys, str(db_path), "clearance", "expiry-sweep",
                            "--as-of", "2026-11-01")
    assert repeat_sweep["expired_count"] == 0
    assert repeat_sweep["already_expired_count"] == 1
