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
    assert len(verb_names) == len(set(verb_names)) == 360


def test_migration_seven_creates_ceremonies_table(tmp_path: Path) -> None:
    assert MIGRATIONS[6][:2] == (7, "honours ceremony table")
    with Store.open(tmp_path / "ceremony.db") as ceremony_store:
        assert ceremony_store.schema_version() == MIGRATIONS[-1][0]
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
        repo.transition("honours-ceremony", int(ceremony["id"]), "held",actor=ACTOR, at=AT)


def test_ceremony_allocates_trophy_awards(repo: Repository) -> None:
    from tests.factories import (
        advance_season,
        bracket_rows,
        ceremony_record,
        complete_playoff,
        completion_view,
        slot_winner,
    )

    setup, bracket = complete_playoff(repo, name="Ceremony Cup", third_place=True)
    ceremony_bronze = bracket_rows(repo, bracket, round_name="third-place")[0]
    assert slot_winner(repo, ceremony_bronze, setup["teams"][2])["third_place_team_id"] \
        == setup["teams"][2]["id"]  # Gamma takes third
    early = completion_view(repo, bracket)
    assert early["ready"] is False
    assert "season_phase:play" in early["blockers"]
    with refused("honours_blocked", message="season_phase"):
        ceremony_record(repo, bracket, held_on="2026-10-14")
    advance_season(repo, setup, "2026-10-15")
    ready = completion_view(repo, bracket, as_of="2026-10-20")
    assert (ready["ready"], ready["blockers"]) == (True, [])
    assert [(p["place"], p["team"]) for p in ready["placements"]] == [
        (1, "Alpha"), (2, "Beta"), (3, "Gamma")]
    outcome = ceremony_record(repo, bracket, notes="Clubhouse")
    ceremony = outcome["ceremony"]
    assert (ceremony["status"], ceremony["notes"]) == ("held", "Clubhouse")
    assert ceremony["champion_team_id"] == setup["teams"][0]["id"]
    assert ceremony["runner_up_team_id"] == setup["teams"][1]["id"]
    assert ceremony["third_place_team_id"] == setup["teams"][2]["id"]
    assert [award["name"] for award in outcome["awards"]] == [
        "Ceremony Cup Champions", "Ceremony Cup Runners-up",
        "Ceremony Cup Third place"]
    assert [award["status"] for award in outcome["awards"]] == ["awarded"] * 3
    with refused("ceremony_exists"):
        ceremony_record(repo, bracket, held_on="2026-10-21")


def test_ceremony_refuses_open_bracket(repo: Repository) -> None:
    from tests.factories import advance_season, ceremony_record, completion_view, seeded_playoff

    setup, bracket, _semis = seeded_playoff(repo, name="Open Ceremony")
    advance_season(repo, setup, "2026-10-17")
    view = completion_view(repo, bracket)
    assert view["ready"] is False
    assert "bracket_not_complete:seeded" in view["blockers"]
    with refused("honours_blocked", message="final_not_decided"):
        ceremony_record(repo, bracket)


def test_season_honours_roll_names_podium_and_pending(repo: Repository) -> None:
    from tests.factories import (
        advance_season,
        bracket_rows,
        ceremony_record,
        complete_playoff,
        honours_roll,
        make_bracket,
        seed_bracket,
        slot_winner,
    )

    setup, bracket = complete_playoff(repo, name="Roll Cup", third_place=True)
    bronze_slot = bracket_rows(repo, bracket, round_name="third-place")[0]
    assert slot_winner(repo, bronze_slot, setup["teams"][3])["slot"]["status"] == "decided"
    advance_season(repo, setup, "2026-10-16")
    ceremony_record(repo, bracket, held_on="2026-10-20")
    pending_cup = make_bracket(repo, setup, name="Pending Cup")
    pending_semis = seed_bracket(repo, pending_cup)
    slot_winner(repo, pending_semis[0], setup["teams"][0])
    pending_final = slot_winner(repo, pending_semis[1], setup["teams"][1])
    slot_winner(repo, pending_final["advanced_to"], setup["teams"][1])
    roll = honours_roll(repo, setup)
    assert [(row["place"], row["team"], row["trophy"]) for row in roll["rows"]] == [
        (1, "Alpha", "Roll Cup Champions"),
        (2, "Beta", "Roll Cup Runners-up"),
        (3, "Delta", "Roll Cup Third place")]
    assert (roll["ceremonies_held"], roll["awards_allocated"]) == (1, 3)
    assert ([row["bracket"] for row in roll["pending_brackets"]],
            roll["complete"]) == (["Pending Cup"], False)
    assert {row["division"] for row in roll["rows"]} == {setup["division"]["name"]}
    before = honours_roll(repo, setup, as_of="2026-10-19")
    assert (before["rows"], before["complete"]) == ([], False)


def test_honours_verbs_through_cli(repo: Repository, db_path, capsys) -> None:
    from tests.factories import advance_season, cli_fails, cli_json, complete_playoff

    setup, bracket = complete_playoff(repo, name="Cli Cup")
    advance_season(repo, setup, "2026-10-18")
    db = str(db_path)
    honours_args = ("bracket", "honours", "--bracket-id", str(bracket["id"]),
                    "--held-on", "2026-10-20")
    refused_err = cli_fails(capsys, db, 1, *honours_args, role="operator")
    assert "role_forbidden" in refused_err
    outcome = cli_json(capsys, db, *honours_args, "--notes", "Cli hall")
    assert outcome["ceremony"]["status"] == "held"
    assert [a["name"] for a in outcome["awards"]] == [
        "Cli Cup Champions", "Cli Cup Runners-up"]
    roll = cli_json(capsys, db, "season", "honours-roll",
                    "--season-id", str(setup["season"]["id"]),
                    "--as-of", "2026-10-31")
    assert [(row["place"], row["team"]) for row in roll["rows"]] == [
        (1, "Alpha"), (2, "Beta")]
    assert (roll["ceremonies_held"], roll["awards_allocated"],
            roll["complete"]) == (1, 2, True)


def test_ceremony_schedule_cancel_reschedule_hold(repo: Repository) -> None:
    from seasonline.playoff_ceremony import (
        cancel_ceremony,
        hold_ceremony,
        reschedule_ceremony,
        schedule_ceremony,
    )
    from tests.factories import advance_season, complete_playoff

    setup, bracket = complete_playoff(repo, name="Lifecycle Cup")
    advance_season(repo, setup, "2026-10-19")
    scheduled = schedule_ceremony(
        repo, int(bracket["id"]), held_on="2026-10-20",
        actor=ACTOR, at=AT, notes="Hall booked")
    ceremony_id = int(scheduled["ceremony"]["id"])
    assert scheduled["ceremony"]["status"] == "scheduled"
    assert repo.store.scalar_int(
        "SELECT COUNT(*) FROM awards WHERE season_id = ?",
        (int(setup["season"]["id"]),)) == 0
    with refused("ceremony_exists"):
        schedule_ceremony(repo, int(bracket["id"]), held_on="2026-10-21",
                          actor=ACTOR, at=AT)
    cancelled = cancel_ceremony(repo, ceremony_id, actor=ACTOR, at=AT,
                                reason="venue flooded")
    assert (cancelled["ceremony"]["status"], cancelled["bracket_id"]) == (
        "cancelled", bracket["id"])
    with refused("ceremony_not_scheduled"):
        hold_ceremony(repo, ceremony_id, actor=ACTOR, at=AT)
    moved = reschedule_ceremony(repo, ceremony_id, held_on="2026-10-27",
                                actor=ACTOR, at=AT)
    assert (moved["ceremony"]["status"], moved["held_on"]) == (
        "scheduled", "2026-10-27")
    held = hold_ceremony(repo, ceremony_id, actor=ACTOR, at=AT)
    assert held["ceremony"]["status"] == "held"
    assert [a["name"] for a in held["awards"]] == [
        "Lifecycle Cup Champions", "Lifecycle Cup Runners-up"]
    with refused("ceremony_already_held"):
        reschedule_ceremony(repo, ceremony_id, held_on="2026-10-28",
                            actor=ACTOR, at=AT)
    with refused("ceremony_not_scheduled"):
        cancel_ceremony(repo, ceremony_id, actor=ACTOR, at=AT,
                        reason="too late")


def _cli_ceremony_setup(repo: Repository, db_path, name: str,
                        third_place: bool = False) -> tuple[dict, dict, str]:
    """Completed bracket in the playoffs phase, ready for ceremony verbs."""
    from tests.factories import advance_season, complete_playoff

    ceremony_setup, ceremony_bracket = complete_playoff(
        repo, name=name, third_place=third_place)
    advance_season(repo, ceremony_setup, "2026-10-19")
    return ceremony_setup, ceremony_bracket, str(db_path)


def test_ceremony_schedule_and_hold_through_cli(
        repo: Repository, db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json

    _setup, bracket, db = _cli_ceremony_setup(repo, db_path, "Scheduled Cup")
    schedule_args = ("ceremony", "schedule", "--bracket-id", str(bracket["id"]),
                     "--held-on", "2026-10-20", "--notes", "Main hall")
    operator_err = cli_fails(capsys, db, 1, *schedule_args, role="operator")
    assert "role_forbidden" in operator_err
    scheduled = cli_json(capsys, db, *schedule_args)
    ceremony_row = scheduled["ceremony"]
    assert (ceremony_row["status"], ceremony_row["notes"]) == (
        "scheduled", "Main hall")
    assert [(place["place"], place["team"]) for place in scheduled["placements"]] == [
        (1, "Alpha"), (2, "Beta")]
    duplicate_err = cli_fails(capsys, db, 1, *schedule_args)
    assert "ceremony_exists" in duplicate_err
    hold_args = ("ceremony", "hold", "--ceremony-id", str(ceremony_row["id"]))
    held = cli_json(capsys, db, *hold_args)
    assert held["ceremony"]["status"] == "held"
    assert [award["name"] for award in held["awards"]] == [
        "Scheduled Cup Champions", "Scheduled Cup Runners-up"]
    rehold_err = cli_fails(capsys, db, 1, *hold_args)
    assert "ceremony_not_scheduled" in rehold_err
    assert repo.store.scalar_int(
        "SELECT COUNT(*) FROM audit_log WHERE entity = 'honours-ceremony'"
        " AND actor != ?", (ACTOR,)) == 0


def _completion_cli(capsys, db: str, bracket: dict, as_of: str) -> dict:
    """Bracket completion picture through the CLI at ``as_of``."""
    from tests.factories import cli_json

    return cli_json(capsys, db, "bracket", "completion",
                    "--bracket-id", str(bracket["id"]), "--as-of", as_of)


def test_ceremony_cancel_reschedule_completion_through_cli(
        repo: Repository, db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json

    _setup, bracket, db = _cli_ceremony_setup(
        repo, db_path, "Moved Cup", third_place=True)
    from tests.factories import bracket_rows, slot_winner

    bronze_slot = bracket_rows(repo, bracket, round_name="third-place")[0]
    slot_winner(repo, bronze_slot, _setup["teams"][2])
    completion = _completion_cli(capsys, db, bracket, "2026-10-20")
    assert completion["ready"] is True
    assert completion["ceremony"] is None
    assert [place["trophy"] for place in completion["placements"]] == [
        "Moved Cup Champions", "Moved Cup Runners-up", "Moved Cup Third place"]
    scheduled = cli_json(
        capsys, db, "ceremony", "schedule", "--bracket-id", str(bracket["id"]),
        "--held-on", "2026-10-20")
    ceremony_id = str(scheduled["ceremony"]["id"])
    cancel_args = ("ceremony", "cancel", "--ceremony-id", ceremony_id,
                   "--reason", "hall double-booked")
    cancel_operator_err = cli_fails(capsys, db, 1, *cancel_args, role="operator")
    assert "role_forbidden" in cancel_operator_err
    cancelled = cli_json(capsys, db, *cancel_args)
    assert cancelled["ceremony"]["status"] == "cancelled"
    moved = cli_json(
        capsys, db, "ceremony", "reschedule", "--ceremony-id", ceremony_id,
        "--held-on", "2026-10-27", "--venue-id", str(_setup["venue"]["id"]))
    assert (moved["ceremony"]["status"], moved["held_on"]) == (
        "scheduled", "2026-10-27")
    assert moved["ceremony"]["venue_id"] == _setup["venue"]["id"]
    after = _completion_cli(capsys, db, bracket, "2026-10-27")
    assert after["ceremony"]["status"] == "scheduled"
    assert after["ceremony"]["held_on"] == "2026-10-27"
    bad_date_err = cli_fails(
        capsys, db, 2, "bracket", "completion", "--bracket-id",
        str(bracket["id"]), "--as-of", "27-10-2026")
    assert "date_format" in bad_date_err
