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
    assert spec.allowed_transitions("withdrawn") == ()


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


def test_team_sheet_generic_transition_is_domain_managed(
        repo: Repository, setup: dict, fixture: dict, alpha: dict) -> None:
    sheet = repo.create(
        "team-sheet",
        {"fixture_id": int(fixture["id"]), "team_id": int(alpha["id"]),
         "submitted_on": "2026-09-04", "starters": "21,22"},
        actor=ACTOR, at=AT, status="submitted")
    with refused("domain_managed_transition"):
        repo.transition("team-sheet", int(sheet["id"]), "locked",
                        actor=ACTOR, at=AT)
