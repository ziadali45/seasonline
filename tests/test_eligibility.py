
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    decide_registration,
    eligibility_findings,
    eligibility_reasons,
    make_player,
    refused,
    register_approved,
    register_for,
    register_pending,
    release_player,
    roster_status,
    team_squad,
)


def test_register_and_approve_updates_squad(repo: Repository, setup: dict, player: dict,
        alpha: dict) -> None:
    test_registration = register_pending(repo, player, alpha, shirt_number=9)
    assert test_registration["status"] == "pending"
    test_approved = decide_registration(repo, test_registration, approve=True)
    assert test_approved["status"] == "approved"
    test_squad = team_squad(repo, setup, alpha)
    assert [(row["full_name"], row["shirt_number"]) for row in test_squad] == [("Alex Star", 9)]
    assert repo.get("team", int(alpha["id"]))["registered_players"] == 1


def test_registration_outside_window_refused_with_reasons(repo: Repository, setup: dict) -> None:
    test_player = make_player(repo, "Early Bird")
    test_reasons = eligibility_reasons(repo, test_player, setup["teams"][0], "2026-06-01")
    assert test_reasons == ["registration opens 2026-07-01"]
    with refused("registration_ineligible", message="closed 2026-09-30"):
        register_pending(repo, test_player, setup["teams"][0], registered_on="2026-10-01")


def test_age_band_uses_season_start(repo: Repository, setup: dict) -> None:
    test_division = setup["division"]
    repo.update("division", int(test_division["id"]), {"max_age": 18}, actor=ACTOR, at=AT)
    test_old = make_player(repo, "Old Pro", date_of_birth="2000-01-01")
    test_reasons = eligibility_reasons(repo, test_old, setup["teams"][0], "2026-08-15")
    assert test_reasons == ["age 26 above division maximum 18"]


def test_double_registration_and_shirt_clash(repo: Repository, setup: dict,
        alpha: dict, beta: dict, player: dict) -> None:
    register_approved(repo, int(player["id"]), int(alpha["id"]), shirt_number=9)
    test_reasons = eligibility_reasons(repo, player, beta, "2026-08-20")
    assert test_reasons == ["already registered with Alpha this season"]
    test_other = make_player(repo, "Ben Other")
    with refused("shirt_taken"):
        register_pending(repo, test_other, alpha, registered_on="2026-08-20", shirt_number=9)


def test_roster_maximum_enforced(repo: Repository, setup: dict, alpha: dict) -> None:
    for test_index in range(4):
        test_player = make_player(repo, f"Player {test_index}")
        register_for(repo, test_player, alpha)
    test_extra = make_player(repo, "Player Extra")
    test_reasons = eligibility_reasons(repo, test_extra, alpha, "2026-08-20")
    assert test_reasons == ["roster full at 4"]
    test_status = roster_status(repo, setup, alpha)
    assert test_status["approved"] == 4 and test_status["places_left"] == 0
    assert test_status["meets_minimum"] is True


def test_youth_consent_required_to_approve(repo: Repository, setup: dict) -> None:
    repo.update("division", int(setup["division"]["id"]), {"min_age": 10, "max_age": 16},
                actor=ACTOR, at=AT)
    young = make_player(repo, "Young One", date_of_birth="2012-05-01")
    test_registration = register_pending(repo, young, setup["teams"][0], consent_recorded=False)
    with refused("consent_missing"):
        decide_registration(repo, test_registration, approve=True)


def test_reject_and_release_paths(repo: Repository, setup: dict, alpha: dict) -> None:
    test_first = make_player(repo, "First Choice")
    registration = register_pending(repo, test_first, alpha)
    rejected = decide_registration(repo, registration, approve=False, reason="incomplete paperwork")
    assert rejected["status"] == "rejected"
    test_second = make_player(repo, "Second Choice")
    test_approved = register_approved(repo, int(test_second["id"]), int(alpha["id"]))
    test_released = release_player(repo, test_approved, "moved away")
    assert test_released["status"] == "released"
    assert repo.get("team", int(alpha["id"]))["registered_players"] == 0


def test_suspended_player_cannot_register(repo: Repository, setup: dict) -> None:
    test_player = make_player(repo, "Banned Player")
    repo.create("suspension", {"player_id": test_player["id"], "starts_on": "2026-08-01",
        "ends_on": "2026-09-01", "matches_banned": 2, "reason": "violent conduct",
    }, actor=ACTOR, at=AT, status="active")
    test_reasons = eligibility_reasons(repo, test_player, setup["teams"][0], "2026-08-15")
    assert test_reasons == ["player is suspended on that date"]


def test_squad_ages_and_shirt_order(repo: Repository, setup: dict, alpha: dict) -> None:
    test_older = make_player(repo, "Older Player", date_of_birth="2000-09-05")
    test_younger = make_player(repo, "Younger Player", date_of_birth="2008-09-06")
    register_approved(repo, int(test_older["id"]), int(alpha["id"]), shirt_number=10)
    register_approved(repo, int(test_younger["id"]), int(alpha["id"]), shirt_number=7)
    test_pending = make_player(repo, "Pending Player")
    register_pending(repo, test_pending, alpha)
    test_squad = team_squad(repo, setup, alpha)
    # Season starts 2026-09-05: older turns 26 that day, younger still 17.
    assert [(test_row["full_name"], test_row["shirt_number"],
             test_row["age_at_season_start"]) for test_row in test_squad] == [
        ("Younger Player", 7, 17), ("Older Player", 10, 26),]
    test_status = roster_status(repo, setup, alpha)
    assert test_status["approved"] == 2 and test_status["pending"] == 1
    assert test_status["meets_minimum"] is True
    assert test_status["places_left"] == 2  # roster_max 4 in factories


def test_retired_player_and_withdrawn_team_blockers(repo: Repository, setup: dict,
        alpha: dict) -> None:
    test_retired = make_player(repo, "Retired Player", status="retired")
    test_reasons = eligibility_reasons(repo, test_retired, alpha, "2026-08-15")
    assert "player is retired" in test_reasons
    repo.transition("team", int(alpha["id"]), "withdrawn", actor=ACTOR, at=AT)
    test_active = make_player(repo, "Active Player")
    test_reasons = eligibility_reasons(repo, test_active, alpha, "2026-08-15")
    assert "team is withdrawn" in test_reasons


def test_eligibility_findings_carry_stable_codes(repo, setup, alpha, player) -> None:

    repo.update("division", int(setup["division"]["id"]),
                {"min_age": 30, "max_age": 40}, actor=ACTOR, at=AT)
    test_young = make_player(repo, "Coded Youngster", date_of_birth="2012-05-01", status="retired")
    findings = eligibility_findings(repo, test_young, alpha, "2026-06-01")
    assert [(test_finding["code"], test_finding["message"]) for test_finding in findings] == [
        ("player_status", "player is retired"),
        ("registration_not_open", "registration opens 2026-07-01"),
        ("age_below_minimum", "age 14 below division minimum 30"),]
    assert all(test_finding["player_id"] == test_young["id"] for test_finding in findings)
    test_reasons = eligibility_reasons(repo, test_young, alpha, "2026-06-01")
    assert test_reasons == [test_finding["message"] for test_finding in findings]


def test_eligibility_findings_empty_when_clear(repo, setup, alpha, player) -> None:

    repo.update("division", int(setup["division"]["id"]),
                {"min_age": None, "max_age": None}, actor=ACTOR, at=AT)
    test_findings = eligibility_findings(repo, player, alpha, "2026-08-15")
    assert test_findings == []


def test_youth_division_max_age_only() -> None:
    from seasonline.domain_eligibility import is_youth_division

    assert is_youth_division({"min_age": None, "max_age": 12}) is True
    assert is_youth_division({"min_age": 18, "max_age": None}) is False
    assert is_youth_division({"min_age": None, "max_age": None}) is False
