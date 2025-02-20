
from seasonline import domain_officials
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    assign_official,
    assignment_conflicts,
    complete_assignment,
    make_fixture,
    make_official,
    official_eligibility,
    official_statement,
    officials_plan,
    refused,
    respond_assignment,
    unassigned_fixtures,
)


def test_required_level_by_tier() -> None:
    assert domain_officials.required_level(1) == 5
    assert domain_officials.required_level(3) == 3
    assert domain_officials.required_level(9) == 1


def test_assign_respond_complete_fee_and_travel(repo: Repository, setup: dict,
        fixture: dict, official: dict) -> None:
    test_assignment = assign_official(repo, fixture, official, fee_cents=6000,
                                 travel_km=20)
    assert test_assignment["status"] == "offered"
    test_confirmed = respond_assignment(repo, test_assignment, accept=True)
    assert test_confirmed["status"] == "confirmed"
    assert test_confirmed["confirmed_on"] == "2026-08-20"
    test_outcome = complete_assignment(repo, test_assignment)
    assert test_outcome["fee_cents"] == 6000
    assert test_outcome["travel_cents"] == 900  # 20 km at 45 cents
    assert test_outcome["total_cents"] == 6900
    assert repo.get("official", int(official["id"]))["fixtures_officiated"] == 1


def test_qualification_and_affiliation_conflicts(repo: Repository, setup: dict,
        fixture: dict) -> None:
    test_junior = make_official(repo, "Junior Ref", qualification_level=2)
    test_conflicts = assignment_conflicts(repo, fixture, test_junior, "referee")
    assert test_conflicts == ["referee level 2 below required 5"]
    affiliated = make_official(repo, "Club Ref", affiliated_team_id=int(setup["teams"][0]["id"])
    )
    test_conflicts = assignment_conflicts(repo, fixture, affiliated, "assistant-1")
    assert test_conflicts == ["official is affiliated with a playing team"]
    with refused("assignment_conflict"):
        assign_official(repo, fixture, test_junior)


def test_double_booking_and_role_taken(repo: Repository, setup4: dict, official: dict) -> None:
    test_first = make_fixture(repo, setup4)
    test_second = make_fixture(repo, setup4, home_team_id=int(setup4["teams"][2]["id"]),
        away_team_id=int(setup4["teams"][3]["id"]), pitch=2, kickoff_at="16:00",
    )
    assign_official(repo, test_first, official)
    test_conflicts = assignment_conflicts(repo, test_second, official, "referee")
    assert any("already covers fixture" in test_conflict for test_conflict in test_conflicts)
    test_other = make_official(repo, "Ref Two")
    test_conflicts = assignment_conflicts(repo, test_first, test_other, "referee")
    assert test_conflicts == ["referee already assigned on this fixture"]


def test_decline_no_show_and_unassigned(repo: Repository, setup: dict,
                                       fixture: dict, official: dict) -> None:
    test_rows = unassigned_fixtures(repo, setup)
    assert [test_row["fixture_id"] for test_row in test_rows] == [fixture["id"]]
    test_assignment = assign_official(repo, fixture, official, fee_cents=6000)
    declined = respond_assignment(repo, test_assignment, accept=False, reason="unavailable")
    assert declined["status"] == "declined"
    test_replacement = make_official(repo, "Ref Two")
    test_second = assign_official(repo, fixture, test_replacement, fee_cents=6000)
    test_outcome = complete_assignment(repo, test_second, no_show=True)
    assert test_outcome["total_cents"] == 0
    assert test_outcome["assignment"]["status"] == "no-show"


def test_official_statement_exact_totals(repo: Repository, setup: dict, official: dict) -> None:
    test_first = make_fixture(repo, setup)
    test_second = make_fixture(repo, setup, round_number=2, scheduled_on="2026-09-12", pitch=2,
    )
    for test_fixture, test_fee, test_km in ((test_first, 6000, 20), (test_second, 6000, 10)):
        test_assignment = assign_official(repo, test_fixture, official, fee_cents=test_fee,
                                     travel_km=test_km)
        complete_assignment(repo, test_assignment)
    test_statement = official_statement(repo, setup, official)
    assert test_statement["completed"] == 2
    assert test_statement["fees_cents"] == 12000
    assert test_statement["travel_km"] == 30
    assert test_statement["travel_cents"] == 1350
    assert test_statement["total_cents"] == 13350


def test_assistant_grade_and_daily_cap(repo: Repository, setup4: dict) -> None:
    test_first = make_fixture(repo, setup4)
    second = make_fixture(repo, setup4, home_team_id=int(setup4["teams"][2]["id"]),
        away_team_id=int(setup4["teams"][3]["id"]), kickoff_at="19:00", pitch=2)
    test_third = make_fixture(
        repo, setup4, home_team_id=int(setup4["teams"][1]["id"]),
        away_team_id=int(setup4["teams"][2]["id"]), scheduled_on="2026-09-09",
        kickoff_at="15:00", pitch=1)
    test_junior = make_official(repo, "Junior Assistant", qualification_level=3)
    test_verdict = official_eligibility(repo, test_first, test_junior, "assistant-1")
    assert test_verdict["required_level"] == 4
    assert test_verdict["eligible"] is False
    assert test_verdict["conflicts"] == ["assistant-1 level 3 below required 4"]
    senior = make_official(repo, "Busy Ref", qualification_level=8)
    for test_target in (test_first, second):
        assign_official(repo, test_target, senior)
    test_capped = official_eligibility(repo, second, senior, "assistant-1", max_matches_per_day=1)
    assert test_capped["conflicts"] == [
        "official already has 1 matches that day (cap 1)"]
    test_next_day = official_eligibility(repo, test_third, senior, "referee", max_matches_per_day=1)
    assert test_next_day["eligible"] is True


def test_officials_plan_ranks_by_load_then_grade(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    make_official(repo, "Senior Ref", qualification_level=9)
    test_junior = make_official(repo, "Junior Ref", qualification_level=5)
    make_official(repo, "Club Ref", qualification_level=9,
              affiliated_team_id=int(alpha["id"]))
    test_plan = officials_plan(repo, fixture)
    test_referee = test_plan["roles"]["referee"]
    assert test_referee["required_level"] == 5
    assert test_referee["filled"] is False
    assert [row["name"] for row in test_referee["candidates"]] == ["Junior Ref", "Senior Ref"]
    test_assistant = test_plan["roles"]["assistant-1"]
    assert test_assistant["required_level"] == 4
    assert [row["name"] for row in test_assistant["candidates"]] == ["Junior Ref", "Senior Ref"]
    assign_official(repo, fixture, test_junior)
    test_after = officials_plan(repo, fixture)
    assert test_after["roles"]["referee"]["filled"] is True
    assert test_after["roles"]["referee"]["candidates"][0]["name"] == "Senior Ref"
    with refused("plan_limit", InputError):
        officials_plan(repo, fixture, limit=0)


def test_officials_plan_excludes_overlap_and_capped(repo: Repository, setup4: dict) -> None:
    test_busy = make_official(repo, "Busy Ref", qualification_level=8)
    test_free = make_official(repo, "Free Ref", qualification_level=8)
    test_fixture = make_fixture(repo, setup4)
    test_other = make_fixture(repo, setup4, home_team_id=int(setup4["teams"][2]["id"]),
        away_team_id=int(setup4["teams"][3]["id"]), pitch=2)
    assign_official(repo, test_other, test_busy)
    test_plan = officials_plan(repo, test_fixture)
    test_names = [test_row["name"] for test_row in test_plan["roles"]["referee"]["candidates"]]
    assert test_names == ["Free Ref"]
    with refused("official_daily_cap", InputError):
        officials_plan(repo, test_fixture, max_matches_per_day=0)
    assert test_free["full_name"] == "Free Ref"


def test_officials_plan_limit_and_filled_roles(
        repo: Repository, setup: dict, fixture: dict) -> None:
    for test_name, test_level in (("Ref A", 5), ("Ref B", 6), ("Ref C", 7), ("Ref D", 8)):
        make_official(repo, test_name, qualification_level=test_level)
    test_plan = officials_plan(repo, fixture, limit=2)
    assert [test_row["name"] for test_row in test_plan["roles"]["referee"]["candidates"]] == [
        "Ref A", "Ref B"]
    assert test_plan["roles"]["assessor"]["required_level"] == 5
    assert test_plan["roles"]["fourth-official"]["required_level"] == 3
    assert test_plan["scheduled_on"] == fixture["scheduled_on"]
    assert test_plan["kickoff_at"] == fixture["kickoff_at"]
