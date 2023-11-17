"""Live eligibility views: exact boundary dates and verdicts."""

from __future__ import annotations

import pytest

from seasonline import eligibility_audit, eligibility_views
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    division_id,
    make_player,
    make_suspension,
    refused,
    set_division_fields,
)

# Season starts 2026-09-05 in factories; division band set per test.
BOUNDARY_CASES = [
    # (date_of_birth, age, category, eligible, turns_min, last_in_band)
    ("2012-09-05", 14, "in_band", True, "2026-09-05", "2028-09-04"),
    ("2012-09-06", 13, "too_young", False, "2026-09-06", "2028-09-05"),
    ("2010-09-06", 15, "in_band", True, "2024-09-06", "2026-09-05"),
    ("2010-09-05", 16, "too_old", False, "2024-09-05", "2026-09-04"),
    ("2012-02-29", 14, "in_band", True, "2026-03-01", "2028-02-28"),
]


@pytest.mark.parametrize(
    ("born", "age", "category", "eligible", "turns_min", "last_day"),
    BOUNDARY_CASES)
def test_age_band_exact_birthday_edges(repo: Repository, setup: dict,
                                       alpha: dict, born: str, age: int,
                                       category: str, eligible: bool,
                                       turns_min: str, last_day: str) -> None:
    set_division_fields(repo, setup, min_age=14, max_age=15)
    player = make_player(repo, f"Edge {born}", date_of_birth=born)
    view = eligibility_views.player_age_band(
        repo, int(player["id"]), team_id=int(alpha["id"]))
    assert (view["age_at_season_start"], view["category"],
            view["eligible"]) == (age, category, eligible)
    assert view["turns_min_age_on"] == turns_min
    assert view["last_in_band_day"] == last_day
    assert view["season_starts_on"] == "2026-09-05"


def test_age_band_playing_up_and_unbanded(repo: Repository, setup: dict,
                                          alpha: dict) -> None:
    young = make_player(repo, "Nearly Fourteen", date_of_birth="2012-09-06")
    unbanded = eligibility_views.player_age_band(
        repo, int(young["id"]), team_id=int(alpha["id"]))
    assert (unbanded["category"], unbanded["eligible"],
            unbanded["turns_min_age_on"]) == ("unbanded", True, None)
    set_division_fields(repo, setup, min_age=14, max_age=15)
    playing_up = eligibility_views.player_age_band(
        repo, int(young["id"]), team_id=int(alpha["id"]), playing_up_years=1)
    assert (playing_up["category"], playing_up["eligible"],
            playing_up["shortfall_years"]) == ("playing_up", True, 1)
    with refused("invalid_playing_up", InputError):
        eligibility_views.player_age_band(
            repo, int(young["id"]), team_id=int(alpha["id"]),
            playing_up_years=4)


@pytest.mark.parametrize(("on", "phase", "fee", "until_open", "late"), [
    ("2026-06-30", "before", 10000, 1, 0),
    ("2026-07-01", "open", 10000, 0, 0),
    ("2026-09-30", "open", 10000, 0, 0),
    ("2026-10-03", "grace", 12500, 0, 3),
    ("2026-10-07", "grace", 15000, 0, 7),
    ("2026-10-08", "grace", 20000, 0, 8),
    ("2026-10-15", "closed", None, 0, 15),
])
def test_registration_window_phases_and_fees(repo: Repository, setup: dict,
                                             on: str, phase: str,
                                             fee: int | None, until_open: int,
                                             late: int) -> None:
    view = eligibility_audit.season_registration_window(
        repo, int(setup["season"]["id"]), on=on, grace_days=14,
        base_fee_cents=10000)
    assert (view["phase"], view["fee_cents"], view["days_until_open"],
            view["days_late"]) == (phase, fee, until_open, late)
    assert (view["opens_on"], view["closes_on"]) == ("2026-07-01", "2026-09-30")


def test_registration_window_counts_live_rows(repo: Repository, setup: dict,
                                              alpha: dict, player: dict) -> None:
    from tests.factories import register_pending

    register_pending(repo, player, alpha)
    view = eligibility_audit.season_registration_window(
        repo, int(setup["season"]["id"]), on="2026-08-15")
    assert (view["phase"], view["deadline_status"],
            view["registrations_pending"],
            view["registrations_approved"]) == ("open", "open", 1, 0)
    closing = eligibility_audit.season_registration_window(
        repo, int(setup["season"]["id"]), on="2026-09-25")
    assert closing["deadline_status"] == "closing_soon"
    assert closing["days_until_close"] == 5


def test_waitlist_order_and_offer_cannot_skip_queue(repo: Repository,
                                                    setup: dict) -> None:
    from seasonline import domain_operations

    def join(name: str, joined_on: str) -> dict:
        return repo.create("waitlist-entry", {
            "division_id": setup["division"]["id"], "team_name": name,
            "joined_on": joined_on}, actor=ACTOR, at=AT, status="waiting")

    second = join("Second Town", "2026-08-05")
    first = join("First Town", "2026-08-01")
    third = join("Third Town", "2026-08-05")
    view = eligibility_audit.division_waitlist_order(
        repo, division_id(setup), as_of="2026-08-20",
        division_capacity=4)
    assert [(row["position"], row["team_name"], row["days_waiting"])
            for row in view["waiting"]] == [
        (1, "First Town", 19), (2, "Second Town", 15), (3, "Third Town", 15)]
    assert (view["next_to_offer"], view["active_teams"],
            view["places_free"]) == (first["id"], 2, 2)
    with refused("waitlist_out_of_order", message="First Town joined earlier"):
        domain_operations.offer_waitlist_place(
            repo, int(second["id"]), offered_on="2026-08-20",
            actor=ACTOR, at=AT)
    domain_operations.offer_waitlist_place(
        repo, int(first["id"]), offered_on="2026-08-20", actor=ACTOR, at=AT,
        offer_days=7)
    after = eligibility_audit.division_waitlist_order(
        repo, division_id(setup), as_of="2026-08-28")
    assert after["next_to_offer"] == second["id"]
    assert [(row["team_name"], row["offer_expires_on"],
             row["offer_expired_at_as_of"]) for row in after["offered"]] == [
        ("First Town", "2026-08-27", True)]
    assert third["status"] == "waiting"


def test_squad_readiness_counts_suspended_and_shortfall(repo: Repository,
                                                        setup: dict,
                                                        alpha: dict) -> None:
    from tests.factories import register_approved, register_pending

    keeper = make_player(repo, "Safe Hands", position="goalkeeper")
    striker = make_player(repo, "Sharp Striker", position="forward")
    banned = make_player(repo, "Banned Winger", position="forward")
    for player in (keeper, striker, banned):
        register_approved(repo, int(player["id"]), int(alpha["id"]))
    pending = make_player(repo, "Pending Prospect", position="midfielder")
    register_pending(repo, pending, alpha)
    make_suspension(repo, banned, ends_on="2026-09-30")
    view = eligibility_views.team_squad_readiness(
        repo, int(alpha["id"]), as_of="2026-09-15", squad_size=3)
    assert (view["approved"], view["pending"], view["available"],
            view["suspended"], view["places_left"]) == (3, 1, 2, 1, 1)
    assert view["available_positions"] == {"forward": 1, "goalkeeper": 1}
    assert view["ready"] is False
    assert view["blockers"] == [{"code": "matchday_squad_short",
                                 "available": 2, "required": 3, "shortfall": 1}]
    assert [(row["player"], row["available"]) for row in view["players"]] == [
        ("Banned Winger", False), ("Safe Hands", True),
        ("Sharp Striker", True)]
    ready = eligibility_views.team_squad_readiness(
        repo, int(alpha["id"]), as_of="2026-10-15", squad_size=3)
    assert (ready["available"], ready["ready"], ready["blockers"]) == (3, True, [])
    assert (view["available_goalkeepers"], view["goalkeeper_cover"],
            view["squad_shortfall"],
            view["pending_can_fill_shortfall"]) == (1, True, 1, True)
    # Suspending the keeper breaks readiness even with a full squad:
    # three available outfielders still cannot start without one.
    make_suspension(repo, keeper, starts_on="2026-10-01",
                    ends_on="2026-10-31", reason="violent-conduct")
    keeperless = eligibility_views.team_squad_readiness(
        repo, int(alpha["id"]), as_of="2026-10-15", squad_size=2)
    assert (keeperless["available"], keeperless["available_goalkeepers"],
            keeperless["goalkeeper_cover"], keeperless["ready"]) == (
        2, 0, False, False)
    assert keeperless["blockers"] == [
        {"code": "no_available_goalkeeper",
         "available_goalkeepers": 0, "required": 1}]
    with refused("squad_size_range", InputError):
        eligibility_views.team_squad_readiness(
            repo, int(alpha["id"]), as_of="2026-09-15", squad_size=0)


def test_transfer_check_free_agent_and_cup_tied(repo: Repository, setup: dict,
                                                alpha: dict, beta: dict,
                                                fixture: dict) -> None:
    from tests.factories import register_approved

    free = make_player(repo, "Free Agent")
    view = eligibility_views.player_transfer_check(
        repo, int(free["id"]), to_team_id=int(beta["id"]), on="2026-08-20")
    assert (view["from_team"], view["eligible"], view["cup_tied"],
            view["reasons"]) == (None, True, False, [])
    contracted = make_player(repo, "Cup Player")
    register_approved(repo, int(contracted["id"]), int(alpha["id"]))
    from tests.factories import record_event

    record_event(repo, fixture, alpha, "goal", 20, contracted)
    uncertified = eligibility_views.player_transfer_check(
        repo, int(contracted["id"]), to_team_id=int(beta["id"]),
        on="2026-08-20")
    assert (uncertified["eligible"], uncertified["cup_tied"],
            uncertified["cup_appearances_for_other"],
            uncertified["reasons"]) == (
        False, True, 1, ["clearance_certificate_missing"])
    certified = eligibility_views.player_transfer_check(
        repo, int(contracted["id"]), to_team_id=int(beta["id"]),
        on="2026-08-20", clearance_certificate=True)
    # Cup-tied locks cup selection only; the league move is eligible.
    assert (certified["eligible"], certified["cup_tied"],
            certified["window_phase"]) == (True, True, "open")
    closed = eligibility_views.player_transfer_check(
        repo, int(contracted["id"]), to_team_id=int(beta["id"]),
        on="2026-10-01", clearance_certificate=True)
    assert (closed["eligible"], closed["window_phase"],
            "window_closed" in closed["reasons"]) == (False, "closed", True)


def test_registration_audit_batch_codes(repo: Repository, setup: dict,
                                        alpha: dict, beta: dict) -> None:
    from tests.factories import register_approved, register_pending

    veteran = make_player(repo, "Veteran Player", date_of_birth="1990-01-01")
    youngster = make_player(repo, "Young Player", date_of_birth="2012-05-01")
    clean = make_player(repo, "Clean Player")
    register_approved(repo, int(veteran["id"]), int(alpha["id"]), shirt_number=9)
    register_approved(repo, int(clean["id"]), int(alpha["id"]), shirt_number=10)
    register_pending(repo, youngster, beta, shirt_number=7)
    # Drift after the write path: band tightens, veteran is suspended,
    # and an import duplicates Alpha's number 9 onto the clean player.
    set_division_fields(repo, setup, min_age=10, max_age=30)
    make_suspension(repo, veteran, matches_banned=1, reason="dissent")
    clean_registration = repo.store.query_one(
        "SELECT id FROM registrations WHERE player_id = ?", (clean["id"],))
    assert clean_registration is not None
    repo.update("registration", int(clean_registration["id"]),
                {"shirt_number": 9}, actor=ACTOR, at=AT)
    audit = eligibility_audit.division_registration_audit(
        repo, division_id(setup), on="2026-09-15")
    assert (audit["registrations_checked"], audit["clean"],
            audit["flagged"]) == (3, 0, 3)
    assert audit["findings_by_code"] == {
        "age_above_maximum": 1, "consent_missing": 1,
        "player_suspended": 1, "shirt_duplicate": 2}
    by_player = {row["player"]: row["codes"] for row in audit["registrations"]}
    assert by_player["Veteran Player"] == [
        "age_above_maximum", "player_suspended", "shirt_duplicate"]
    assert by_player["Clean Player"] == ["shirt_duplicate"]
    assert by_player["Young Player"] == ["consent_missing"]
    # Per-team roll-up: Alpha carries both shirt duplicates plus the
    # veteran's age and suspension findings; Beta only the consent gap.
    assert [(item["team"], item["checked"], item["clean"],
             item["flagged"], item["codes"])
            for item in audit["team_summaries"]] == [
        ("Alpha", 2, 0, 2, {"age_above_maximum": 1,
                            "player_suspended": 1,
                            "shirt_duplicate": 2}),
        ("Beta", 1, 0, 1, {"consent_missing": 1})]
