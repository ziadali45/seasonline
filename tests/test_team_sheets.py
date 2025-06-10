"""Team sheets: entity shape, migration and lifecycle guards."""

from pathlib import Path

from seasonline.cli_registry import all_verbs
from seasonline.repository import Repository
from seasonline.specs import entity
from seasonline.store import MIGRATIONS, Store
from tests.factories import ACTOR, AT, catalogue_commands, refused
from tests.factories import registered_squad as _squad


def test_team_sheet_spec_declares_matchday_shape() -> None:
    test_spec = entity("team-sheet")
    assert test_spec.table == "team_sheets"
    assert test_spec.statuses == ("submitted", "locked", "withdrawn")
    assert test_spec.unique == (("fixture_id", "team_id"),)
    assert test_spec.domain_managed is True
    test_fields = {test_item.name: test_item for test_item in test_spec.fields}
    assert test_fields["fixture_id"].ref == "fixture"
    assert test_fields["team_id"].ref == "team"
    assert test_fields["captain_player_id"].ref == "player"
    assert test_fields["starters"].required is True
    assert test_fields["submitted_on"].kind == "date"
    assert test_spec.allowed_transitions("submitted") == ("locked", "withdrawn")
    assert test_spec.allowed_transitions("locked") == ("withdrawn",)
    assert test_spec.allowed_transitions("withdrawn") == ("submitted",)


def test_team_sheet_generic_verbs_exist_once() -> None:
    names = [test_verb.name for test_verb in all_verbs()]
    sheet_verbs = [test_name for test_name in names if test_name.startswith("team-sheet ")]
    assert sorted(sheet_verbs) == [
        "team-sheet add", "team-sheet list", "team-sheet lock",
        "team-sheet show", "team-sheet submit", "team-sheet transition",
        "team-sheet update", "team-sheet withdraw"]
    assert len(names) == len(set(names)) == catalogue_commands()


def test_migration_six_creates_team_sheets_on_old_database(tmp_path: Path) -> None:
    assert MIGRATIONS[5][:2] == (6, "team sheet table")
    test_path = tmp_path / "pre-sheet.db"
    with Store.open(test_path) as test_store:
        assert test_store.schema_version() == MIGRATIONS[-1][0]
        test_tables = {str(test_row["name"]) for test_row in test_store.query(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert "team_sheets" in test_tables
        test_columns = [str(test_row["name"]) for test_row in test_store.query(
            "PRAGMA table_info(team_sheets)")]
        assert test_columns == ["id", "status", "created_at", "updated_at",
                           "fixture_id", "team_id", "submitted_on",
                           "formation", "captain_player_id", "starters",
                           "substitutes", "notes"]


def test_team_sheet_unique_per_fixture_and_team(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    test_payload = {"fixture_id": int(fixture["id"]), "team_id": int(alpha["id"]),
               "submitted_on": "2026-09-04", "starters": "11,12"}
    test_created = repo.create("team-sheet", test_payload, actor=ACTOR, at=AT, status="submitted")
    assert test_created["status"] == "submitted"
    with refused("unique_violation"):
        repo.create("team-sheet", test_payload, actor=ACTOR, at=AT, status="submitted")
    with refused("domain_managed_transition"):
        repo.transition("team-sheet", int(test_created["id"]), "locked", actor=ACTOR, at=AT)


def test_submit_sheet_stores_canonical_ids(
        repo: Repository, setup: dict, fixture: dict, alpha: dict, beta: dict) -> None:
    from tests.factories import submit_sheet

    players = _squad(repo, alpha, ("Ana Keeper", "Ben Back", "Cid Wing"))
    test_sheet = submit_sheet(repo, fixture, alpha, players[:2], players[2:],
                         captain_player_id=int(players[0]["id"]))
    assert test_sheet["status"] == "submitted"
    assert test_sheet["starters"] == f"{players[0]['id']},{players[1]['id']}"
    assert test_sheet["substitutes"] == str(players[2]["id"])
    assert test_sheet["submitted_on"] == "2026-09-04"


    from tests.factories import make_player, make_team

    players = [make_player(repo, "Dee Mid"), make_player(repo, "Eli Mid")]
    test_outsider = make_team(repo, int(setup["division"]["id"]), "Outsiders")
    with refused("sheet_team_not_playing"):
        submit_sheet(repo, fixture, test_outsider, players)
    with refused("sheet_submitted_late"):
        submit_sheet(repo, fixture, alpha, players, submitted_on="2026-09-06")
    with refused("sheet_shape_invalid", message="starters_short:1<2"):
        submit_sheet(repo, fixture, alpha, players[:1])
    with refused("sheet_shape_invalid", message="duplicate_player:"):
        submit_sheet(repo, fixture, alpha, players, players[:1])
    with refused("sheet_shape_invalid", message="captain_not_starting:"):
        submit_sheet(repo, fixture, alpha, players, captain_player_id=int(players[0]["id"]) + 500)

    from tests.factories import submit_sheet

    test_five = [make_player(repo, test_name) for test_name in
            ("Fay One", "Gil Two", "Hal Three", "Ivy Four", "Jay Five")]
    with refused("sheet_squad_over_roster", message="squad 5 over roster_max 4"):
        submit_sheet(repo, fixture, beta, test_five[:2], test_five[2:])


def test_lineup_check_clear_when_registered_and_cleared(
        repo: Repository, setup: dict, fixture: dict, alpha: dict, beta: dict) -> None:
    from tests.factories import submit_sheet

    test_pair = _squad(repo, alpha, ("Kim Safe", "Lou Safe"), cleared=True)
    submit_sheet(repo, fixture, alpha, test_pair)
    from tests.factories import lineup_check

    test_verdict = lineup_check(repo, fixture, alpha)
    assert test_verdict["ok"] is True
    assert test_verdict["eligible_ids"] == [int(test_pair[0]["id"]), int(test_pair[1]["id"])]
    assert test_verdict["sheet_status"] == "submitted"
    assert test_verdict["fixture_on"] == "2026-09-05"


    from tests.factories import make_suspension, submit_sheet

    test_pair = _squad(repo, beta, ("Mel Banned", "Ned Noclear"))
    from tests.factories import record_clearance

    record_clearance(repo, test_pair[0], expires_on="2027-06-30", provider="Club Medic")
    make_suspension(repo, test_pair[0])
    submit_sheet(repo, fixture, beta, test_pair)
    from tests.factories import lineup_check

    test_verdict = lineup_check(repo, fixture, beta)
    assert test_verdict["ok"] is False
    assert test_verdict["blockers"] == [
        {"player_id": int(test_pair[0]["id"]),
         "code": "suspended_on_fixture_date"},
        {"player_id": int(test_pair[1]["id"]), "code": "clearance_not_valid"}]


def test_sheet_lock_and_withdraw_lifecycle(
        repo: Repository, setup: dict, fixture: dict, alpha: dict, beta: dict) -> None:
    from tests.factories import lineup_check, lock_sheet, make_team, submit_sheet

    test_missing = lineup_check(repo, fixture, alpha)
    assert test_missing["blockers"] == [{"player_id": None, "code": "sheet_missing"}]
    test_outsider = make_team(repo, int(setup["division"]["id"]), "Gatecrashers")
    with refused("sheet_team_not_playing"):
        lineup_check(repo, fixture, test_outsider)
    test_alpha_pair = _squad(repo, alpha, ("Ola Ready", "Pam Ready"))
    test_alpha_sheet = submit_sheet(repo, fixture, alpha, test_alpha_pair)
    with refused("sheet_lineup_ineligible", message="clearance_not_valid"):
        lock_sheet(repo, test_alpha_sheet)
    assert repo.get("team-sheet", int(test_alpha_sheet["id"]))["status"] == "submitted"
    for test_player in test_alpha_pair:
        from tests.factories import record_clearance

        record_clearance(repo, test_player, expires_on="2027-06-30", provider="Club Medic")
    assert lock_sheet(repo, test_alpha_sheet)["status"] == "locked"
    with refused("sheet_not_lockable"):
        lock_sheet(repo, test_alpha_sheet)
    test_beta_pair = _squad(repo, beta, ("Quin Sub", "Rae Sub"))
    test_beta_sheet = submit_sheet(repo, fixture, beta, test_beta_pair)
    from tests.factories import withdraw_sheet

    test_withdrawn = withdraw_sheet(repo, test_beta_sheet, "wrong formation lodged")
    assert test_withdrawn["status"] == "withdrawn"
    with refused("sheet_not_withdrawable"):
        withdraw_sheet(repo, test_beta_sheet, "again")


def _locked_alpha_sheet(repo: Repository, fixture: dict, alpha: dict) -> tuple:
    from tests.factories import lock_sheet, submit_sheet

    locked_squad = _squad(repo, alpha, ("Sam Start", "Tom Start",
                                 "Uma Bench", "Val Bench"), cleared=True)
    locked_sheet = submit_sheet(repo, fixture, alpha, locked_squad[:2], locked_squad[2:])
    lock_sheet(repo, locked_sheet)
    repo.domain_transition("fixture", int(fixture["id"]), "confirmed", ACTOR, AT)
    return locked_squad, locked_sheet


def test_record_substitution_against_locked_sheet(
        repo: Repository, setup: dict, fixture: dict, alpha: dict, beta: dict) -> None:

    test_squad, _sheet = _locked_alpha_sheet(repo, fixture, alpha)
    from tests.factories import record_substitution

    test_event = record_substitution(repo, fixture, alpha, test_squad[0], test_squad[2], 63)
    assert test_event["event_type"] == "substitution"
    assert test_event["detail"] == f"off={test_squad[0]['id']} on={test_squad[2]['id']}"
    with refused("substitution_not_legal", message="return_not_allowed:"):
        record_substitution(repo, fixture, alpha, test_squad[1], test_squad[0], 70)
    test_rolled = record_substitution(repo, fixture, alpha, test_squad[1], test_squad[0],
                                 71, rolling=True)
    assert test_rolled["minute"] == 71


    from tests.factories import submit_sheet, withdraw_sheet

    test_pair = _squad(repo, beta, ("Wes One", "Xiu Two"))
    test_sheet = submit_sheet(repo, fixture, beta, test_pair)
    with refused("sheet_already_submitted"):
        submit_sheet(repo, fixture, beta, test_pair)
    withdraw_sheet(repo, test_sheet, "correction")
    test_resubmitted = submit_sheet(repo, fixture, beta, test_pair)
    assert test_resubmitted["id"] == test_sheet["id"]
    assert test_resubmitted["status"] == "submitted"
    with refused("sheet_not_locked"):
        from tests.factories import record_substitution

        record_substitution(repo, fixture, beta, test_pair[0], test_pair[1], 50)


def test_malformed_stored_substitution_detail_refuses_typed(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    from seasonline.errors import StorageError
    from tests.factories import record_substitution

    malformed_squad, _malformed_sheet = _locked_alpha_sheet(repo, fixture, alpha)
    repo.create("match-event",
        {"fixture_id": int(fixture["id"]), "team_id": int(alpha["id"]),
         "player_id": int(malformed_squad[2]["id"]), "event_type": "substitution",
         "minute": 55, "detail": "off=soon"}, actor=ACTOR, at=AT, status="recorded")
    with refused("substitution_detail_malformed", StorageError, message="off=soon"):
        record_substitution(repo, fixture, alpha, malformed_squad[0], malformed_squad[3], 63)


def test_fixture_for_team_has_one_public_home() -> None:
    from seasonline import domain_sheets, sheets_locking

    assert domain_sheets.fixture_for_team is sheets_locking.fixture_for_team
    assert "fixture_for_team" in sheets_locking.__all__
