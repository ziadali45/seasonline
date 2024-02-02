"""Team sheets: entity shape, migration and lifecycle guards."""

from pathlib import Path

from seasonline.cli_registry import all_verbs
from seasonline.repository import Repository
from seasonline.specs import entity
from seasonline.store import MIGRATIONS, Store
from tests.factories import ACTOR, AT, refused


def test_team_sheet_spec_declares_matchday_shape() -> None:
    spec = entity("team-sheet")
    assert spec.table == "team_sheets"
    assert spec.statuses == ("submitted", "locked", "withdrawn")
    assert spec.unique == (("fixture_id", "team_id"),)
    assert spec.domain_managed is True
    fields = {item.name: item for item in spec.fields}
    assert fields["fixture_id"].ref == "fixture"
    assert fields["team_id"].ref == "team"
    assert fields["captain_player_id"].ref == "player"
    assert fields["starters"].required is True
    assert fields["submitted_on"].kind == "date"
    assert spec.allowed_transitions("submitted") == ("locked", "withdrawn")
    assert spec.allowed_transitions("locked") == ("withdrawn",)
    assert spec.allowed_transitions("withdrawn") == ("submitted",)


def test_team_sheet_generic_verbs_exist_once() -> None:
    names = [verb.name for verb in all_verbs()]
    sheet_verbs = [name for name in names if name.startswith("team-sheet ")]
    assert sorted(sheet_verbs) == [
        "team-sheet add", "team-sheet list", "team-sheet show",
        "team-sheet transition", "team-sheet update"]
    assert len(names) == len(set(names)) == 332


def test_migration_six_creates_team_sheets_on_old_database(
        tmp_path: Path) -> None:
    assert MIGRATIONS[-1][0] == 6
    assert MIGRATIONS[-1][1] == "team sheet table"
    path = tmp_path / "pre-sheet.db"
    with Store.open(path) as store:
        assert store.schema_version() == 6
        tables = {str(row["name"]) for row in store.query(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert "team_sheets" in tables
        columns = [str(row["name"]) for row in store.query(
            "PRAGMA table_info(team_sheets)")]
        assert columns == ["id", "status", "created_at", "updated_at",
                           "fixture_id", "team_id", "submitted_on",
                           "formation", "captain_player_id", "starters",
                           "substitutes", "notes"]


def test_team_sheet_unique_per_fixture_and_team(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    payload = {"fixture_id": int(fixture["id"]), "team_id": int(alpha["id"]),
               "submitted_on": "2026-09-04", "starters": "11,12"}
    created = repo.create("team-sheet", payload, actor=ACTOR, at=AT,
                          status="submitted")
    assert created["status"] == "submitted"
    with refused("unique_violation"):
        repo.create("team-sheet", payload, actor=ACTOR, at=AT,
                    status="submitted")
    with refused("domain_managed_transition"):
        repo.transition("team-sheet", int(created["id"]), "locked",
                        actor=ACTOR, at=AT)


def _squad(repo: Repository, team: dict, names: tuple[str, ...]) -> list:
    from tests.factories import make_registered_player

    return [make_registered_player(repo, name, team) for name in names]


def test_submit_sheet_stores_canonical_ids(
        repo: Repository, setup: dict, fixture: dict, alpha: dict,
        beta: dict) -> None:
    from tests.factories import submit_sheet

    players = _squad(repo, alpha, ("Ana Keeper", "Ben Back", "Cid Wing"))
    sheet = submit_sheet(repo, fixture, alpha, players[:2], players[2:],
                         captain_player_id=int(players[0]["id"]))
    assert sheet["status"] == "submitted"
    assert sheet["starters"] == f"{players[0]['id']},{players[1]['id']}"
    assert sheet["substitutes"] == str(players[2]["id"])
    assert sheet["submitted_on"] == "2026-09-04"


    from tests.factories import make_player, make_team

    players = [make_player(repo, "Dee Mid"), make_player(repo, "Eli Mid")]
    outsider = make_team(repo, int(setup["division"]["id"]), "Outsiders")
    with refused("sheet_team_not_playing"):
        submit_sheet(repo, fixture, outsider, players)
    with refused("sheet_submitted_late"):
        submit_sheet(repo, fixture, alpha, players,
                     submitted_on="2026-09-06")
    with refused("sheet_shape_invalid", message="starters_short:1<2"):
        submit_sheet(repo, fixture, alpha, players[:1])
    with refused("sheet_shape_invalid", message="duplicate_player:"):
        submit_sheet(repo, fixture, alpha, players, players[:1])
    with refused("sheet_shape_invalid", message="captain_not_starting:"):
        submit_sheet(repo, fixture, alpha, players,
                     captain_player_id=int(players[0]["id"]) + 500)

    from tests.factories import submit_sheet

    five = [make_player(repo, name) for name in
            ("Fay One", "Gil Two", "Hal Three", "Ivy Four", "Jay Five")]
    with refused("sheet_squad_over_roster", message="squad 5 over roster_max 4"):
        submit_sheet(repo, fixture, beta, five[:2], five[2:])


def _clear(repo: Repository, player: dict, expires: str = "2027-06-30") -> None:
    from seasonline import domain_compliance

    domain_compliance.record_clearance(
        repo, player_id=int(player["id"]), cleared_on="2026-08-01",
        expires_on=expires, actor=ACTOR, at=AT, provider="Club Medic")


def test_lineup_check_clear_when_registered_and_cleared(
        repo: Repository, setup: dict, fixture: dict, alpha: dict,
        beta: dict) -> None:
    from tests.factories import submit_sheet

    pair = _squad(repo, alpha, ("Kim Safe", "Lou Safe"))
    for player in pair:
        _clear(repo, player)
    submit_sheet(repo, fixture, alpha, pair)
    from tests.factories import lineup_check

    verdict = lineup_check(repo, fixture, alpha)
    assert verdict["ok"] is True
    assert verdict["eligible_ids"] == [int(pair[0]["id"]), int(pair[1]["id"])]
    assert verdict["sheet_status"] == "submitted"
    assert verdict["fixture_on"] == "2026-09-05"


    from tests.factories import make_suspension, submit_sheet

    pair = _squad(repo, beta, ("Mel Banned", "Ned Noclear"))
    _clear(repo, pair[0])
    make_suspension(repo, pair[0])
    submit_sheet(repo, fixture, beta, pair)
    from tests.factories import lineup_check

    verdict = lineup_check(repo, fixture, beta)
    assert verdict["ok"] is False
    assert verdict["blockers"] == [
        {"player_id": int(pair[0]["id"]),
         "code": "suspended_on_fixture_date"},
        {"player_id": int(pair[1]["id"]), "code": "clearance_not_valid"}]


def test_sheet_lock_and_withdraw_lifecycle(
        repo: Repository, setup: dict, fixture: dict, alpha: dict,
        beta: dict) -> None:
    from seasonline import domain_sheets
    from tests.factories import lineup_check, lock_sheet, make_team, submit_sheet

    missing = lineup_check(repo, fixture, alpha)
    assert missing["blockers"] == [{"player_id": None, "code": "sheet_missing"}]
    outsider = make_team(repo, int(setup["division"]["id"]), "Gatecrashers")
    with refused("sheet_team_not_playing"):
        domain_sheets.lineup_check(repo, int(fixture["id"]),
                                   team_id=int(outsider["id"]))
    alpha_pair = _squad(repo, alpha, ("Ola Ready", "Pam Ready"))
    alpha_sheet = submit_sheet(repo, fixture, alpha, alpha_pair)
    with refused("sheet_lineup_ineligible", message="clearance_not_valid"):
        lock_sheet(repo, alpha_sheet)
    assert repo.get("team-sheet", int(alpha_sheet["id"]))["status"] == "submitted"
    for player in alpha_pair:
        _clear(repo, player)
    assert lock_sheet(repo, alpha_sheet)["status"] == "locked"
    with refused("sheet_not_lockable"):
        lock_sheet(repo, alpha_sheet)
    beta_pair = _squad(repo, beta, ("Quin Sub", "Rae Sub"))
    beta_sheet = submit_sheet(repo, fixture, beta, beta_pair)
    from tests.factories import withdraw_sheet

    withdrawn = withdraw_sheet(repo, beta_sheet, "wrong formation lodged")
    assert withdrawn["status"] == "withdrawn"
    with refused("sheet_not_withdrawable"):
        withdraw_sheet(repo, beta_sheet, "again")


def _locked_alpha_sheet(repo: Repository, fixture: dict, alpha: dict) -> tuple:
    from tests.factories import lock_sheet, submit_sheet

    squad = _squad(repo, alpha, ("Sam Start", "Tom Start",
                                 "Uma Bench", "Val Bench"))
    for player in squad:
        _clear(repo, player)
    sheet = submit_sheet(repo, fixture, alpha, squad[:2], squad[2:])
    lock_sheet(repo, sheet)
    repo.domain_transition("fixture", int(fixture["id"]), "confirmed",
                           ACTOR, AT)
    return squad, sheet


def test_record_substitution_against_locked_sheet(
        repo: Repository, setup: dict, fixture: dict, alpha: dict,
        beta: dict) -> None:

    squad, _sheet = _locked_alpha_sheet(repo, fixture, alpha)
    from tests.factories import record_substitution

    event = record_substitution(repo, fixture, alpha, squad[0], squad[2], 63)
    assert event["event_type"] == "substitution"
    assert event["detail"] == f"off={squad[0]['id']} on={squad[2]['id']}"
    with refused("substitution_not_legal", message="return_not_allowed:"):
        record_substitution(repo, fixture, alpha, squad[1], squad[0], 70)
    rolled = record_substitution(repo, fixture, alpha, squad[1], squad[0],
                                 71, rolling=True)
    assert rolled["minute"] == 71


    from tests.factories import submit_sheet, withdraw_sheet

    pair = _squad(repo, beta, ("Wes One", "Xiu Two"))
    sheet = submit_sheet(repo, fixture, beta, pair)
    with refused("sheet_already_submitted"):
        submit_sheet(repo, fixture, beta, pair)
    withdraw_sheet(repo, sheet, "correction")
    resubmitted = submit_sheet(repo, fixture, beta, pair)
    assert resubmitted["id"] == sheet["id"]
    assert resubmitted["status"] == "submitted"
    with refused("sheet_not_locked"):
        from tests.factories import record_substitution

        record_substitution(repo, fixture, beta, pair[0], pair[1], 50)
