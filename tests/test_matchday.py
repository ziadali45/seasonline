
from seasonline import domain_matchday, domain_officials
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    make_fixture,
    make_player,
    refused,
    register_approved,
)


def _squads(repo: Repository, setup: dict, per_team: int = 2) -> None:
    for team in setup["teams"]:
        for index in range(per_team):
            player = make_player(
                repo, f"{team['name']} Player {index}",
                email=f"{team['name'].lower()}{index}@example.org",
            )
            register_approved(repo, int(player["id"]), int(team["id"]))


def _referee(repo: Repository, fixture: dict) -> None:
    official = repo.create(
        "official", {"full_name": "Ref One", "qualification_level": 6},
        actor=ACTOR, at=AT, status="active",
    )
    assignment = domain_officials.assign_official(
        repo, fixture_id=int(fixture["id"]), official_id=int(official["id"]),
        assignment_role="referee", actor=ACTOR, at=AT,
    )
    domain_officials.respond_assignment(
        repo, int(assignment["id"]), accept=True, actor=ACTOR, at=AT,
        on="2026-08-20",
    )


def test_readiness_lists_all_blockers(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup, venue_id=None)
    readiness = domain_matchday.fixture_readiness(
        repo, int(fixture["id"]), as_of="2026-09-01"
    )
    assert readiness["ready"] is False
    assert readiness["blockers"] == [
        "no venue assigned",
        "no confirmed referee",
        "Alpha has 0 approved players, division minimum is 2",
        "Beta has 0 approved players, division minimum is 2",
    ]
    # No approved players means no missing clearances: that check passes.
    assert readiness["score"] == 15
    assert readiness["completed_checks"] == ["clearances"]
    assert [row["name"] for row in readiness["scored_blockers"]] == [
        "venue", "officials", "squads", "kit", "communications"]


def test_confirm_refuses_until_ready_then_confirms(
    repo: Repository, setup: dict,
    fixture: dict,
) -> None:
    with refused("fixture_not_ready", message="no confirmed referee"):
        domain_matchday.confirm_fixture(
            repo, int(fixture["id"]), as_of="2026-09-01",
            actor=ACTOR, at=AT,
        )
    _squads(repo, setup)
    _referee(repo, fixture)
    readiness = domain_matchday.fixture_readiness(
        repo, int(fixture["id"]), as_of="2026-09-01"
    )
    assert readiness["fixture_id"] == fixture["id"]
    assert readiness["scheduled_on"] == "2026-09-05"
    assert readiness["ready"] is True
    assert readiness["blockers"] == []
    # Hard gate clear, wider checklist not: no clearances, kit or comms.
    assert readiness["score"] == 70
    assert readiness["verdict"] == "blocked"
    assert readiness["completed_checks"] == ["venue", "officials", "squads"]
    assert readiness["scored_blockers"] == [
        {"name": "clearances", "severity": "critical", "weight": 15},
        {"name": "kit", "severity": "minor", "weight": 10},
        {"name": "communications", "severity": "minor", "weight": 5},
    ]
    assert readiness["minutes_to_kickoff"] == 6660
    confirmed = domain_matchday.confirm_fixture(
        repo, int(fixture["id"]), as_of="2026-09-01", actor=ACTOR, at=AT
    )
    assert confirmed["status"] == "confirmed"


def test_suspended_player_blocks_readiness(repo: Repository, setup: dict, fixture: dict,) -> None:
    _squads(repo, setup)
    _referee(repo, fixture)
    player = repo.list_rows("player", order_by="id")[0]
    repo.create("suspension", {
        "player_id": player["id"], "starts_on": "2026-09-01",
        "ends_on": "2026-09-30", "matches_banned": 2,
        "reason": "violent conduct",
    }, actor=ACTOR, at=AT, status="active")
    readiness = domain_matchday.fixture_readiness(
        repo, int(fixture["id"]), as_of="2026-09-01"
    )
    assert readiness["ready"] is False
    assert readiness["blockers"] == [
        f"{player['full_name']} is suspended on 2026-09-05"
    ]
    assert "clearances" not in readiness["completed_checks"]
