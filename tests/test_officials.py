
from seasonline import domain_officials, domain_scheduling
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, assign_official, make_fixture, refused


def _official(repo: Repository, name: str = "Ref One", **overrides: object) -> dict:
    payload: dict = {"full_name": name, "qualification_level": 6}
    payload.update(overrides)
    status = payload.pop("status", "active")
    return repo.create("official", payload, actor=ACTOR, at=AT, status=status)


def test_required_level_by_tier() -> None:
    assert domain_officials.required_level(1) == 5
    assert domain_officials.required_level(3) == 3
    assert domain_officials.required_level(9) == 1


def test_assign_respond_complete_fee_and_travel(repo: Repository, setup: dict,
        fixture: dict) -> None:
    official = _official(repo)
    assignment = assign_official(repo, fixture, official, fee_cents=6000,
                                 travel_km=20)
    assert assignment["status"] == "offered"
    confirmed = domain_officials.respond_assignment(
        repo, int(assignment["id"]), accept=True, actor=ACTOR, at=AT,
        on="2026-08-20",
    )
    assert confirmed["status"] == "confirmed"
    assert confirmed["confirmed_on"] == "2026-08-20"
    outcome = domain_officials.complete_assignment(
        repo, int(assignment["id"]), actor=ACTOR, at=AT
    )
    assert outcome["fee_cents"] == 6000
    assert outcome["travel_cents"] == 900  # 20 km at 45 cents
    assert outcome["total_cents"] == 6900
    assert repo.get("official", int(official["id"]))["fixtures_officiated"] == 1


def test_qualification_and_affiliation_conflicts(repo: Repository, setup: dict,
        fixture: dict) -> None:
    junior = _official(repo, "Junior Ref", qualification_level=2)
    conflicts = domain_officials.assignment_conflicts(
        repo, fixture_id=int(fixture["id"]), official_id=int(junior["id"]),
        assignment_role="referee",
    )
    assert conflicts == ["referee level 2 below required 5"]
    affiliated = _official(
        repo, "Club Ref", affiliated_team_id=int(setup["teams"][0]["id"])
    )
    conflicts = domain_officials.assignment_conflicts(
        repo, fixture_id=int(fixture["id"]), official_id=int(affiliated["id"]),
        assignment_role="assistant-1",
    )
    assert conflicts == ["official is affiliated with a playing team"]
    with refused("assignment_conflict"):
        assign_official(repo, fixture, junior)


def test_double_booking_and_role_taken(repo: Repository, setup4: dict) -> None:
    first = make_fixture(repo, setup4)
    second = make_fixture(
        repo, setup4, home_team_id=int(setup4["teams"][2]["id"]),
        away_team_id=int(setup4["teams"][3]["id"]), pitch=2, kickoff_at="16:00",
    )
    official = _official(repo)
    assign_official(repo, first, official)
    conflicts = domain_officials.assignment_conflicts(
        repo, fixture_id=int(second["id"]), official_id=int(official["id"]),
        assignment_role="referee",
    )
    assert any("already covers fixture" in conflict for conflict in conflicts)
    other = _official(repo, "Ref Two")
    conflicts = domain_officials.assignment_conflicts(
        repo, fixture_id=int(first["id"]), official_id=int(other["id"]),
        assignment_role="referee",
    )
    assert conflicts == ["referee already assigned on this fixture"]


def test_decline_no_show_and_unassigned(repo: Repository, setup: dict, fixture: dict) -> None:
    rows = domain_officials.unassigned_fixtures(
        repo, division_id=int(setup["division"]["id"]), as_of="2026-09-01"
    )
    assert [row["fixture_id"] for row in rows] == [fixture["id"]]
    official = _official(repo)
    assignment = assign_official(repo, fixture, official, fee_cents=6000)
    declined = domain_officials.respond_assignment(
        repo, int(assignment["id"]), accept=False, actor=ACTOR, at=AT,
        on="2026-08-20", reason="unavailable",
    )
    assert declined["status"] == "declined"
    replacement = _official(repo, "Ref Two")
    second = assign_official(repo, fixture, replacement, fee_cents=6000)
    outcome = domain_officials.complete_assignment(
        repo, int(second["id"]), actor=ACTOR, at=AT, no_show=True
    )
    assert outcome["total_cents"] == 0
    assert outcome["assignment"]["status"] == "no-show"


def test_official_statement_exact_totals(repo: Repository, setup: dict) -> None:
    first = make_fixture(repo, setup)
    second = make_fixture(
        repo, setup, round_number=2, scheduled_on="2026-09-12", pitch=2,
    )
    official = _official(repo)
    for fixture, fee, km in ((first, 6000, 20), (second, 6000, 10)):
        assignment = assign_official(repo, fixture, official, fee_cents=fee,
                                     travel_km=km)
        domain_officials.complete_assignment(
            repo, int(assignment["id"]), actor=ACTOR, at=AT
        )
    statement = domain_officials.official_statement(
        repo, int(official["id"]), season_id=int(setup["season"]["id"])
    )
    assert statement["completed"] == 2
    assert statement["fees_cents"] == 12000
    assert statement["travel_km"] == 30
    assert statement["travel_cents"] == 1350
    assert statement["total_cents"] == 13350


def test_assistant_grade_and_daily_cap(repo: Repository, setup4: dict) -> None:
    first = make_fixture(repo, setup4)
    second = make_fixture(
        repo, setup4, home_team_id=int(setup4["teams"][2]["id"]),
        away_team_id=int(setup4["teams"][3]["id"]), kickoff_at="19:00", pitch=2)
    third = make_fixture(
        repo, setup4, home_team_id=int(setup4["teams"][1]["id"]),
        away_team_id=int(setup4["teams"][2]["id"]), scheduled_on="2026-09-09",
        kickoff_at="15:00", pitch=1)
    junior = _official(repo, "Junior Assistant", qualification_level=3)
    verdict = domain_officials.official_eligibility(
        repo, fixture_id=int(first["id"]), official_id=int(junior["id"]),
        assignment_role="assistant-1")
    assert verdict["required_level"] == 4
    assert verdict["eligible"] is False
    assert verdict["conflicts"] == ["assistant-1 level 3 below required 4"]
    senior = _official(repo, "Busy Ref", qualification_level=8)
    for target in (first, second):
        assign_official(repo, target, senior)
    capped = domain_officials.official_eligibility(
        repo, fixture_id=int(second["id"]), official_id=int(senior["id"]),
        assignment_role="assistant-1", max_matches_per_day=1)
    assert capped["conflicts"] == [
        "official already has 1 matches that day (cap 1)"]
    next_day = domain_officials.official_eligibility(
        repo, fixture_id=int(third["id"]), official_id=int(senior["id"]),
        assignment_role="referee", max_matches_per_day=1)
    assert next_day["eligible"] is True


def test_officials_plan_ranks_by_load_then_grade(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    _official(repo, "Senior Ref", qualification_level=9)
    junior = _official(repo, "Junior Ref", qualification_level=5)
    _official(repo, "Club Ref", qualification_level=9,
              affiliated_team_id=int(alpha["id"]))
    plan = domain_officials.officials_plan(repo, fixture_id=int(fixture["id"]))
    referee = plan["roles"]["referee"]
    assert referee["required_level"] == 5
    assert referee["filled"] is False
    assert [row["name"] for row in referee["candidates"]] == [
        "Junior Ref", "Senior Ref"]
    assistant = plan["roles"]["assistant-1"]
    assert assistant["required_level"] == 4
    assert [row["name"] for row in assistant["candidates"]] == [
        "Junior Ref", "Senior Ref"]
    assign_official(repo, fixture, junior)
    after = domain_officials.officials_plan(repo, fixture_id=int(fixture["id"]))
    assert after["roles"]["referee"]["filled"] is True
    assert after["roles"]["referee"]["candidates"][0]["name"] == "Senior Ref"
    with refused("plan_limit", InputError):
        domain_officials.officials_plan(repo, fixture_id=int(fixture["id"]),
                                        limit=0)


def test_officials_plan_excludes_overlap_and_capped(
        repo: Repository, setup4: dict) -> None:
    busy = _official(repo, "Busy Ref", qualification_level=8)
    free = _official(repo, "Free Ref", qualification_level=8)
    fixture = make_fixture(repo, setup4)
    other = domain_scheduling.schedule_fixture(
        repo, division_id=int(setup4["division"]["id"]),
        home_team_id=int(setup4["teams"][2]["id"]),
        away_team_id=int(setup4["teams"][3]["id"]), round_number=1,
        scheduled_on="2026-09-05", kickoff_at="15:00", actor=ACTOR, at=AT,
        venue_id=int(setup4["venue"]["id"]), pitch=2)
    assign_official(repo, other, busy)
    plan = domain_officials.officials_plan(repo, fixture_id=int(fixture["id"]))
    names = [row["name"] for row in plan["roles"]["referee"]["candidates"]]
    assert names == ["Free Ref"]
    with refused("official_daily_cap", InputError):
        domain_officials.officials_plan(
            repo, fixture_id=int(fixture["id"]), max_matches_per_day=0)
    assert free["full_name"] == "Free Ref"


def test_officials_plan_limit_and_filled_roles(
        repo: Repository, setup: dict, fixture: dict) -> None:
    for name, level in (("Ref A", 5), ("Ref B", 6), ("Ref C", 7), ("Ref D", 8)):
        _official(repo, name, qualification_level=level)
    plan = domain_officials.officials_plan(
        repo, fixture_id=int(fixture["id"]), limit=2)
    assert [row["name"] for row in plan["roles"]["referee"]["candidates"]] == [
        "Ref A", "Ref B"]
    assert plan["roles"]["assessor"]["required_level"] == 5
    assert plan["roles"]["fourth-official"]["required_level"] == 3
    assert plan["scheduled_on"] == fixture["scheduled_on"]
    assert plan["kickoff_at"] == fixture["kickoff_at"]
