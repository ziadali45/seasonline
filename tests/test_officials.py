import pytest

from seasonline import domain_officials
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_fixture


def _official(repo: Repository, name: str = "Ref One", **overrides: object) -> dict:
    payload: dict = {"full_name": name, "qualification_level": 6}
    payload.update(overrides)
    status = payload.pop("status", "active")
    return repo.create("official", payload, actor=ACTOR, at=AT, status=status)


def test_required_level_by_tier() -> None:
    assert domain_officials.required_level(1) == 5
    assert domain_officials.required_level(3) == 3
    assert domain_officials.required_level(9) == 1


def test_assign_respond_complete_fee_and_travel(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup)
    official = _official(repo)
    assignment = domain_officials.assign_official(
        repo, fixture_id=int(fixture["id"]), official_id=int(official["id"]),
        assignment_role="referee", actor=ACTOR, at=AT,
        fee_cents=6000, travel_km=20,
    )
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


def test_qualification_and_affiliation_conflicts(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup)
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
    with pytest.raises(RefusalError) as caught:
        domain_officials.assign_official(
            repo, fixture_id=int(fixture["id"]), official_id=int(junior["id"]),
            assignment_role="referee", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "assignment_conflict"


def test_double_booking_and_role_taken(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
    first = make_fixture(repo, setup)
    second = make_fixture(
        repo, setup, home_team_id=int(setup["teams"][2]["id"]),
        away_team_id=int(setup["teams"][3]["id"]), pitch=2, kickoff_at="16:00",
    )
    official = _official(repo)
    domain_officials.assign_official(
        repo, fixture_id=int(first["id"]), official_id=int(official["id"]),
        assignment_role="referee", actor=ACTOR, at=AT,
    )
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


def test_decline_no_show_and_unassigned(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup)
    rows = domain_officials.unassigned_fixtures(
        repo, division_id=int(setup["division"]["id"]), as_of="2026-09-01"
    )
    assert [row["fixture_id"] for row in rows] == [fixture["id"]]
    official = _official(repo)
    assignment = domain_officials.assign_official(
        repo, fixture_id=int(fixture["id"]), official_id=int(official["id"]),
        assignment_role="referee", actor=ACTOR, at=AT, fee_cents=6000,
    )
    declined = domain_officials.respond_assignment(
        repo, int(assignment["id"]), accept=False, actor=ACTOR, at=AT,
        on="2026-08-20", reason="unavailable",
    )
    assert declined["status"] == "declined"
    replacement = _official(repo, "Ref Two")
    second = domain_officials.assign_official(
        repo, fixture_id=int(fixture["id"]), official_id=int(replacement["id"]),
        assignment_role="referee", actor=ACTOR, at=AT, fee_cents=6000,
    )
    outcome = domain_officials.complete_assignment(
        repo, int(second["id"]), actor=ACTOR, at=AT, no_show=True
    )
    assert outcome["total_cents"] == 0
    assert outcome["assignment"]["status"] == "no-show"


def test_official_statement_exact_totals(
    repo: Repository, setup: dict
) -> None:
    first = make_fixture(repo, setup)
    second = make_fixture(
        repo, setup, round_number=2, scheduled_on="2026-09-12", pitch=2,
    )
    official = _official(repo)
    for fixture, fee, km in ((first, 6000, 20), (second, 6000, 10)):
        assignment = domain_officials.assign_official(
            repo, fixture_id=int(fixture["id"]),
            official_id=int(official["id"]), assignment_role="referee",
            actor=ACTOR, at=AT, fee_cents=fee, travel_km=km,
        )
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
