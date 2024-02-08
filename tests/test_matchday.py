
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    assign_official,
    confirm_fixture,
    fixture_readiness,
    make_fixture,
    make_player,
    refused,
    register_approved,
    respond_assignment,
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
    assignment = assign_official(repo, fixture, official)
    respond_assignment(repo, assignment)


def test_readiness_lists_all_blockers(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup, venue_id=None)
    readiness = fixture_readiness(repo, fixture)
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
    fixture: dict,) -> None:
    with refused("fixture_not_ready", message="no confirmed referee"):
        confirm_fixture(repo, fixture)
    _squads(repo, setup)
    _referee(repo, fixture)
    readiness = fixture_readiness(repo, fixture)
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
    assert readiness["sheets_locked"] == 0
    assert [row["sheet_status"] for row in readiness["team_sheets"]] == [
        None, None]
    confirmed = confirm_fixture(repo, fixture)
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
    readiness = fixture_readiness(repo, fixture)
    assert readiness["ready"] is False
    assert readiness["blockers"] == [
        f"{player['full_name']} is suspended on 2026-09-05"
    ]
    assert "clearances" not in readiness["completed_checks"]


def test_readiness_reports_sheet_status_per_side(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    from tests.factories import make_registered_player, submit_sheet

    pair = [make_registered_player(repo, name, alpha)
            for name in ("Sheet One", "Sheet Two")]
    submit_sheet(repo, fixture, alpha, pair)
    readiness = fixture_readiness(repo, fixture)
    assert readiness["team_sheets"] == [
        {"team_id": alpha["id"], "sheet_status": "submitted",
         "starters": 2, "substitutes": 0, "formation": None},
        {"team_id": setup["teams"][1]["id"], "sheet_status": None,
         "starters": 0, "substitutes": 0, "formation": None}]
    assert readiness["sheets_locked"] == 0
