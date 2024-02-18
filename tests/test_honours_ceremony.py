"""Honours ceremony: entity shape, migration and lifecycle guards."""

from pathlib import Path

from seasonline.cli_registry import all_verbs
from seasonline.repository import Repository
from seasonline.specs import entity
from seasonline.store import MIGRATIONS, Store
from tests.factories import ACTOR, AT, refused


def _complete_bracket(repo: Repository, setup: dict, name: str) -> dict:
    return repo.create("playoff-bracket",
                       {"division_id": int(setup["division"]["id"]),
                        "name": name, "seeds": 4},
                       actor=ACTOR, at=AT, status="complete")


def test_ceremony_spec_declares_honours_shape() -> None:
    spec = entity("honours-ceremony")
    assert (spec.table, spec.domain_managed) == ("honours_ceremonies", True)
    assert spec.statuses == ("scheduled", "held", "cancelled")
    assert spec.unique == (("bracket_id",),)
    refs = {item.name: item.ref for item in spec.fields if item.kind == "ref"}
    assert refs == {"season_id": "season", "bracket_id": "playoff-bracket",
                    "venue_id": "venue", "champion_team_id": "team",
                    "runner_up_team_id": "team", "third_place_team_id": "team"}
    assert spec.field_map()["held_on"].kind == "date"
    assert spec.allowed_transitions("scheduled") == ("held", "cancelled")
    assert spec.allowed_transitions("held") == ()
    assert spec.allowed_transitions("cancelled") == ("scheduled",)


def test_ceremony_generic_verbs_exist_once() -> None:
    verb_names = [verb.name for verb in all_verbs()]
    ceremony_verbs = [name for name in verb_names
                      if name.startswith("honours-ceremony ")]
    assert sorted(ceremony_verbs) == [
        "honours-ceremony add", "honours-ceremony list",
        "honours-ceremony show", "honours-ceremony transition",
        "honours-ceremony update"]
    assert len(verb_names) == len(set(verb_names)) == 345


def test_migration_seven_creates_ceremonies_table(tmp_path: Path) -> None:
    assert MIGRATIONS[-1][:2] == (7, "honours ceremony table")
    with Store.open(tmp_path / "ceremony.db") as ceremony_store:
        assert ceremony_store.schema_version() == 7
        pragma = ceremony_store.query("PRAGMA table_info(honours_ceremonies)")
    assert [str(row["name"]) for row in pragma] == [
        "id", "status", "created_at", "updated_at", "season_id",
        "bracket_id", "held_on", "venue_id", "champion_team_id",
        "runner_up_team_id", "third_place_team_id", "notes"]


def test_ceremony_unique_per_bracket(repo: Repository, setup: dict) -> None:
    bracket = _complete_bracket(repo, setup, "Cup")
    payload = {"season_id": int(setup["season"]["id"]),
               "bracket_id": int(bracket["id"]), "held_on": "2027-05-30"}
    created = repo.create("honours-ceremony", payload, actor=ACTOR, at=AT,
                          status="scheduled")
    assert (created["status"], created["held_on"]) == ("scheduled", "2027-05-30")
    with refused("unique_violation", message="honours_ceremonies"):
        repo.create("honours-ceremony", payload, actor=ACTOR, at=AT,
                    status="scheduled")


def test_ceremony_transition_is_domain_managed(repo: Repository, setup: dict) -> None:
    bracket = _complete_bracket(repo, setup, "Shield")
    ceremony = repo.create(
        "honours-ceremony",
        {"season_id": int(setup["season"]["id"]),
         "bracket_id": int(bracket["id"]), "held_on": "2027-05-31"},
        actor=ACTOR, at=AT, status="scheduled")
    with refused("domain_managed_transition", message="honours-ceremony"):
        repo.transition("honours-ceremony", int(ceremony["id"]), "held",
                        actor=ACTOR, at=AT)
