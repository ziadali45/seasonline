"""End-to-end matchday: sheets, lock, substitution, incident, result."""

from seasonline.repository import Repository
from tests.factories import (
    confirm_fixture,
    confirmed_referee,
    correct_result,
    dispute_result,
    fixture_readiness,
    lineup_check,
    lock_sheet,
    record_result,
    record_substitution,
    registered_squad,
    report_incident,
    resolve_incident,
    result_confirmation,
    submit_sheet,
    verify_result,
)


def test_full_matchday_flow(repo: Repository, setup: dict, fixture: dict,
                            alpha: dict, beta: dict) -> None:
    alpha_squad = registered_squad(repo, alpha, ("Ana Keeper", "Ben Back",
                                   "Cid Wing"), cleared=True)
    beta_squad = registered_squad(repo, beta, ("Dee Mid", "Eli Mid", "Fay Wide"),
                            cleared=True)
    alpha_sheet = submit_sheet(repo, fixture, alpha, alpha_squad[:2],
                               alpha_squad[2:],
                               captain_player_id=int(alpha_squad[0]["id"]))
    beta_sheet = submit_sheet(repo, fixture, beta, beta_squad[:2],
                              beta_squad[2:],
                              captain_player_id=int(beta_squad[0]["id"]))
    for team in (alpha, beta):
        verdict = lineup_check(repo, fixture, team)
        assert verdict["ok"] is True
        assert verdict["blockers"] == []
    confirmed_referee(repo, fixture, name="Flow Referee", level=8)
    flow_readiness = fixture_readiness(repo, fixture)
    assert (flow_readiness["ready"], flow_readiness["sheets_locked"]) == (True, 0)
    locked = (lock_sheet(repo, alpha_sheet)["status"],
              lock_sheet(repo, beta_sheet)["status"])
    assert locked == ("locked", "locked")
    assert fixture_readiness(repo, fixture)["sheets_locked"] == 2
    assert confirm_fixture(repo, fixture)["status"] == "confirmed"
    change = record_substitution(repo, fixture, alpha, alpha_squad[1],
                                 alpha_squad[2], 63)
    assert change["event_type"] == "substitution"
    incident = report_incident(repo, fixture)
    assert incident["effective_severity"] == "high"
    assert incident["acknowledge_by"] == "2026-09-05T17:40:00"
    resolved = resolve_incident(
        repo, {"id": incident["id"]}, "Generator replaced")
    assert resolved["status"] == "resolved"
    result = record_result(repo, fixture, 2, 1)
    confirmation = result_confirmation(repo, result, "2026-09-06")
    assert (confirmation["state"], confirmation["can_confirm"]) == (
        "awaiting_confirmation", True)
    assert verify_result(repo, result)["status"] == "verified"
    corrected = correct_result(repo, result, 2, 2)
    assert corrected["status"] == "disputed"
    assert repo.get("fixture", int(fixture["id"]))["away_score"] == 2
    assert verify_result(repo, corrected)["status"] == "verified"
    disputed = dispute_result(repo, corrected, "away captain query")
    assert disputed["status"] == "disputed"
    final = result_confirmation(repo, disputed, "2026-09-19")
    assert (final["state"], final["can_correct"]) == ("disputed", True)
    closed = result_confirmation(repo, disputed, "2026-09-20")
    assert (closed["state"], closed["can_correct"]) == (
        "disputed_closed", False)
