"""Dual registration and reserve call-up engine tests."""

import random

from seasonline.errors import InputError
from seasonline.reserve_pathway import (
    CallUpEntry,
    DualEntry,
    dual_registration_board,
    reserve_callup_board,
)
from tests.factories import assert_refusals


def test_dual_board_exact_blockers_and_shares() -> None:
    board = dual_registration_board([
        DualEntry(1, "Clear Kid", "Alpha U14", "Alpha", 12, 4),
        DualEntry(2, "Senior Heavy", "Beta U14", "Beta", 4, 12),
        DualEntry(3, "Same Side", "Gamma", "Gamma", 2, 2),
        DualEntry(4, "No Consent", "Delta U14", "Delta", 20, 15,
                  dual_consent_recorded=False),
        DualEntry(5, "Unused", "Epsilon U14", "Epsilon", 0, 0)])
    assert (board.dual_clear, board.dual_blocked) == (2, 3)
    assert board.dual_clear_basis_points == 4000
    by_name = {line.dual_line_name: line for line in board.dual_lines}
    assert by_name["Clear Kid"].dual_line_senior_basis_points == 2500
    assert by_name["Senior Heavy"].dual_line_blockers == (
        "senior_share_over_cap:7500/6000",)
    assert by_name["Same Side"].dual_line_blockers == ("same_team:Gamma",)
    assert by_name["No Consent"].dual_line_blockers == (
        "consent_missing", "combined_over_cap:35/30")
    assert by_name["Unused"].dual_line_status == "clear"


def test_callup_board_exact_statuses() -> None:
    board = reserve_callup_board([
        CallUpEntry(1, "Cover", 9, 2),
        CallUpEntry(2, "One Away", 8, 5),
        CallUpEntry(3, "Past Line", 7, 6),
        CallUpEntry(4, "Moved Up", 3, 11, callup_senior_registered=True)],
        senior_cap=5)
    assert (board.callup_within_cap, board.callup_at_cap,
            board.callup_over_cap, board.callup_registered) == (1, 1, 1, 1)
    remaining = {line.callup_line_name: line.callup_line_remaining
                 for line in board.callup_lines}
    assert remaining == {"Cover": 3, "One Away": 0, "Past Line": 0,
                         "Moved Up": 0}


def test_reserve_pathway_refusals() -> None:
    dual = DualEntry(1, "Kid", "Alpha U14", "Alpha", 1, 1)
    callup = CallUpEntry(1, "Reserve", 1, 1)
    refusal_cases = (
        ("dual_combined_cap", lambda: dual_registration_board(
            [dual], combined_cap=0)),
        ("dual_senior_share_cap", lambda: dual_registration_board(
            [dual], senior_share_cap_bp=10_001)),
        ("dual_entries_empty", lambda: dual_registration_board([])),
        ("dual_player_id", lambda: dual_registration_board(
            [dual._replace(dual_player_id=0)])),
        ("dual_player_name", lambda: dual_registration_board(
            [dual._replace(dual_name=" ")])),
        ("dual_team_name", lambda: dual_registration_board(
            [dual._replace(dual_senior_team="")])),
        ("dual_appearances", lambda: dual_registration_board(
            [dual._replace(dual_youth_appearances=-1)])),
        ("dual_player_duplicate", lambda: dual_registration_board([dual, dual])),
        ("callup_senior_cap", lambda: reserve_callup_board(
            [callup], senior_cap=0)),
        ("callup_entries_empty", lambda: reserve_callup_board([])),
        ("callup_player_id", lambda: reserve_callup_board(
            [callup._replace(callup_player_id=0)])),
        ("callup_player_name", lambda: reserve_callup_board(
            [callup._replace(callup_name="")])),
        ("callup_appearances", lambda: reserve_callup_board(
            [callup._replace(callup_senior_appearances=-2)])),
        ("callup_player_duplicate", lambda: reserve_callup_board(
            [callup, callup])),
    )
    assert_refusals(refusal_cases, InputError)


def test_reserve_pathway_property_partitions() -> None:
    rng = random.Random(515001)
    for trial in range(120):
        duals = [DualEntry(index + 1, f"D{trial}-{index}", "Youth", "Senior",
                           rng.randint(0, 25), rng.randint(0, 25),
                           dual_consent_recorded=rng.random() > 0.2)
                 for index in range(rng.randint(1, 15))]
        dual_board = dual_registration_board(duals)
        assert dual_board.dual_clear + dual_board.dual_blocked == len(duals)
        callups = [CallUpEntry(index + 1, f"C{trial}-{index}",
                               rng.randint(0, 20), rng.randint(0, 12),
                               callup_senior_registered=rng.random() > 0.7)
                   for index in range(rng.randint(1, 12))]
        callup_board = reserve_callup_board(callups, senior_cap=4)
        assert (callup_board.callup_within_cap + callup_board.callup_at_cap
                + callup_board.callup_over_cap
                + callup_board.callup_registered) == len(callups)
        for line in callup_board.callup_lines:
            assert line.callup_line_remaining >= 0


def _dual_setup(repo, setup):
    from tests.factories import ACTOR, AT, make_division, make_player, make_team

    youth_division = make_division(
        repo, int(setup["season"]["id"]), name="Under-14", tier=2,
        min_age=12, max_age=13)
    youth_team = make_team(repo, int(youth_division["id"]), "Alpha U14",
                           club_name="Alpha")
    dual_player = make_player(repo, "Dual Kid", date_of_birth="2013-03-10")
    for team in (youth_team, setup["teams"][0]):
        dual_payload = {"player_id": dual_player["id"], "team_id": team["id"],
                        "season_id": int(setup["season"]["id"]),
                        "registered_on": "2026-08-15", "consent_recorded": True}
        repo.create("registration", dual_payload, actor=ACTOR, at=AT,
                    status="approved")
    return dual_player


def test_season_dual_registration_board(repo, setup) -> None:
    from seasonline.youth_adapters import season_dual_registration

    _dual_setup(repo, setup)
    board = season_dual_registration(
        repo, int(setup["season"]["id"]), as_of="2026-10-01")
    assert (board["clear"], board["blocked"]) == (1, 0)
    assert board["dual_players"][0]["youth_team"] == "Alpha U14"
    assert board["dual_players"][0]["senior_team"] == "Alpha"
    assert board["dual_players"][0]["combined_appearances"] == 0


def test_season_dual_registration_refuses_empty(repo, setup) -> None:
    from seasonline.errors import RefusalError
    from seasonline.youth_adapters import season_dual_registration
    from tests.factories import refused

    with refused("dual_no_registrations", RefusalError):
        season_dual_registration(repo, int(setup["season"]["id"]),
                                 as_of="2026-10-02")


def test_season_dual_registration_cli_refusal(capsys, demo_db: str) -> None:
    from tests.factories import cli_fails

    output = cli_fails(capsys, demo_db, 1, "season", "dual-registration",
                       "--season-id", "1", "--as-of", "2026-10-03")
    assert "dual_no_registrations" in output
