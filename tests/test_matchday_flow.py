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
    test_alpha_squad = registered_squad(repo, alpha, ("Ana Keeper", "Ben Back",
                                   "Cid Wing"), cleared=True)
    test_beta_squad = registered_squad(repo, beta, ("Dee Mid", "Eli Mid", "Fay Wide"),
                            cleared=True)
    test_alpha_sheet = submit_sheet(repo, fixture, alpha, test_alpha_squad[:2],
                               test_alpha_squad[2:],
                               captain_player_id=int(test_alpha_squad[0]["id"]))
    test_beta_sheet = submit_sheet(repo, fixture, beta, test_beta_squad[:2],
                              test_beta_squad[2:],
                              captain_player_id=int(test_beta_squad[0]["id"]))
    for test_team in (alpha, beta):
        test_verdict = lineup_check(repo, fixture, test_team)
        assert test_verdict["ok"] is True
        assert test_verdict["blockers"] == []
    confirmed_referee(repo, fixture, name="Flow Referee", level=8)
    test_flow_readiness = fixture_readiness(repo, fixture)
    assert (test_flow_readiness["ready"], test_flow_readiness["sheets_locked"]) == (True, 0)
    test_locked = (lock_sheet(repo, test_alpha_sheet)["status"],
              lock_sheet(repo, test_beta_sheet)["status"])
    assert test_locked == ("locked", "locked")
    assert fixture_readiness(repo, fixture)["sheets_locked"] == 2
    assert confirm_fixture(repo, fixture)["status"] == "confirmed"
    test_change = record_substitution(repo, fixture, alpha, test_alpha_squad[1],
                                 test_alpha_squad[2], 63)
    assert test_change["event_type"] == "substitution"
    test_incident = report_incident(repo, fixture)
    assert test_incident["effective_severity"] == "high"
    assert test_incident["acknowledge_by"] == "2026-09-05T17:40:00"
    test_resolved = resolve_incident(
        repo, {"id": test_incident["id"]}, "Generator replaced")
    assert test_resolved["status"] == "resolved"
    test_result = record_result(repo, fixture, 2, 1)
    test_confirmation = result_confirmation(repo, test_result, "2026-09-06")
    assert (test_confirmation["state"], test_confirmation["can_confirm"]) == (
        "awaiting_confirmation", True)
    assert verify_result(repo, test_result)["status"] == "verified"
    test_corrected = correct_result(repo, test_result, 2, 2)
    assert test_corrected["status"] == "disputed"
    assert repo.get("fixture", int(fixture["id"]))["away_score"] == 2
    assert verify_result(repo, test_corrected)["status"] == "verified"
    test_disputed = dispute_result(repo, test_corrected, "away captain query")
    assert test_disputed["status"] == "disputed"
    test_final = result_confirmation(repo, test_disputed, "2026-09-19")
    assert (test_final["state"], test_final["can_correct"]) == ("disputed", True)
    test_closed = result_confirmation(repo, test_disputed, "2026-09-20")
    assert (test_closed["state"], test_closed["can_correct"]) == (
        "disputed_closed", False)
