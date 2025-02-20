
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    approved_squads,
    confirm_fixture,
    confirmed_referee,
    fixture_readiness,
    make_fixture,
    refused,
)


def test_readiness_lists_all_blockers(repo: Repository, setup: dict) -> None:
    test_fixture = make_fixture(repo, setup, venue_id=None)
    test_blocked_readiness = fixture_readiness(repo, test_fixture)
    assert test_blocked_readiness["ready"] is False
    assert test_blocked_readiness["blockers"] == [
        "no venue assigned",
        "no confirmed referee",
        "Alpha has 0 approved players, division minimum is 2",
        "Beta has 0 approved players, division minimum is 2",
    ]
    # No approved players means no missing clearances: that check passes.
    assert test_blocked_readiness["score"] == 15
    assert test_blocked_readiness["completed_checks"] == ["clearances"]
    assert [test_row["name"] for test_row in test_blocked_readiness["scored_blockers"]] == [
        "venue", "officials", "squads", "kit", "communications"]


def test_confirm_refuses_until_ready_then_confirms(
    repo: Repository, setup: dict,
    fixture: dict,) -> None:
    with refused("fixture_not_ready", message="no confirmed referee"):
        confirm_fixture(repo, fixture)
    approved_squads(repo, setup)
    confirmed_referee(repo, fixture)
    test_ready_readiness = fixture_readiness(repo, fixture)
    assert test_ready_readiness["fixture_id"] == fixture["id"]
    assert test_ready_readiness["scheduled_on"] == "2026-09-05"
    assert test_ready_readiness["ready"] is True
    assert test_ready_readiness["blockers"] == []
    # Hard gate clear, wider checklist not: no clearances, kit or comms.
    assert test_ready_readiness["score"] == 70
    assert test_ready_readiness["verdict"] == "blocked"
    assert test_ready_readiness["completed_checks"] == ["venue", "officials", "squads"]
    assert test_ready_readiness["scored_blockers"] == [
        {"name": "clearances", "severity": "critical", "weight": 15},
        {"name": "kit", "severity": "minor", "weight": 10},
        {"name": "communications", "severity": "minor", "weight": 5},
    ]
    assert test_ready_readiness["minutes_to_kickoff"] == 6660
    assert test_ready_readiness["sheets_locked"] == 0
    assert [test_row["sheet_status"] for test_row in test_ready_readiness["team_sheets"]] == [
        None, None]
    test_confirmed = confirm_fixture(repo, fixture)
    assert test_confirmed["status"] == "confirmed"


def test_suspended_player_blocks_readiness(repo: Repository, setup: dict, fixture: dict,) -> None:
    approved_squads(repo, setup)
    confirmed_referee(repo, fixture)
    test_player = repo.list_rows("player", order_by="id")[0]
    repo.create("suspension", {
        "player_id": test_player["id"], "starts_on": "2026-09-01",
        "ends_on": "2026-09-30", "matches_banned": 2,
        "reason": "violent conduct",
    }, actor=ACTOR, at=AT, status="active")
    test_suspended_readiness = fixture_readiness(repo, fixture)
    assert test_suspended_readiness["ready"] is False
    assert test_suspended_readiness["blockers"] == [
        f"{test_player['full_name']} is suspended on 2026-09-05"
    ]
    assert "clearances" not in test_suspended_readiness["completed_checks"]


def test_readiness_reports_sheet_status_per_side(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    from tests.factories import make_registered_player, submit_sheet

    test_pair = [make_registered_player(repo, test_name, alpha)
            for test_name in ("Sheet One", "Sheet Two")]
    submit_sheet(repo, fixture, alpha, test_pair)
    test_sheet_readiness = fixture_readiness(repo, fixture)
    assert test_sheet_readiness["team_sheets"] == [
        {"team_id": alpha["id"], "sheet_status": "submitted",
         "starters": 2, "substitutes": 0, "formation": None},
        {"team_id": setup["teams"][1]["id"], "sheet_status": None,
         "starters": 0, "substitutes": 0, "formation": None}]
    assert test_sheet_readiness["sheets_locked"] == 0


def test_readiness_score_block_after_kickoff_is_not_scored() -> None:
    from datetime import date

    from seasonline.domain_matchday import _score_block
    from seasonline.matchday_planning import ReadinessFacts

    test_facts = ReadinessFacts(
        venue_confirmed=True, officials_confirmed=True,
        squads_registered=True, clearances_valid=True,
        kit_issued=True, communications_sent=True)
    test_fixture = {"scheduled_on": "2026-09-05", "kickoff_at": "15:00"}
    test_late = _score_block(test_facts, test_fixture, date(2026, 9, 6))  # type: ignore[arg-type]
    assert test_late["score"] is None
    assert test_late["assessment_note"] == "as_of is after kickoff; not scored"
    test_early = _score_block(test_facts, test_fixture, date(2026, 9, 5))  # type: ignore[arg-type]
    assert test_early["score"] == 100
    assert test_early["minutes_to_kickoff"] == 900
