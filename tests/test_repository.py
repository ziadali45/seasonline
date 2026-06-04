from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_league, make_team, refused


def test_create_get_list_round_trip(repo: Repository, league: dict) -> None:
    assert league["status"] == "active"
    assert repo.get("league", int(league["id"]))["code"] == league["code"]
    assert repo.count("league") == 1
    assert [test_row["code"] for test_row in repo.list_rows("league")] == [league["code"]]


def test_unknown_and_derived_fields_refused(repo: Repository, setup: dict, alpha: dict) -> None:
    with refused("unknown_field", InputError):
        repo.create("league", {"name": "X", "code": "X", "nope": 1}, actor=ACTOR, at=AT)
    with refused("derived_field", InputError):
        repo.update("team", int(alpha["id"]), {"points": 99}, actor=ACTOR, at=AT)


def test_required_choice_range_and_ref_validation(repo: Repository) -> None:
    with refused("field_required", InputError):
        repo.create("league", {"code": "X"}, actor=ACTOR, at=AT)
    with refused("field_choice", InputError):
        repo.create("league", {"name": "X", "code": "X", "sport": "curling"}, actor=ACTOR, at=AT)
    with refused("reference_missing"):
        repo.create("season", {
            "league_id": 999, "name": "S", "starts_on": "2026-09-01",
            "ends_on": "2027-05-01", "registration_opens_on": "2026-07-01",
            "registration_closes_on": "2026-08-01",
        }, actor=ACTOR, at=AT)


def test_unique_violation_is_typed(repo: Repository) -> None:
    test_first = make_league(repo)
    with refused("unique_violation"):
        make_league(repo, name="Other", code=test_first["code"])


def test_transition_lifecycle_and_domain_managed(repo: Repository, league: dict) -> None:
    test_updated = repo.transition("league", int(league["id"]), "suspended", actor=ACTOR, at=AT)
    assert test_updated["status"] == "suspended"
    with refused("transition_same"):
        repo.transition("league", int(league["id"]), "suspended", actor=ACTOR, at=AT)
    test_setup = league_setup(repo, ("Gamma", "Delta"))
    test_division = test_setup["division"]
    test_fixture = repo.create("fixture", {
        "division_id": test_division["id"], "home_team_id": test_setup["teams"][0]["id"],
        "away_team_id": test_setup["teams"][1]["id"], "round_number": 1,
        "scheduled_on": "2026-09-05", "kickoff_at": "15:00",
    }, actor=ACTOR, at=AT, status="scheduled")
    with refused("domain_managed_transition"):
        repo.transition("fixture", int(test_fixture["id"]), "played", actor=ACTOR, at=AT)


def test_list_filters_allowlisted(repo: Repository, setup3: dict) -> None:
    test_division_id = int(setup3["division"]["id"])
    test_rows = repo.list_rows("team", filters={"division_id": test_division_id,
                                           "name__gt": "Alpha"}, order_by="name")
    assert [test_row["name"] for test_row in test_rows] == ["Beta", "Gamma"]
    with refused("filter_unknown", InputError):
        repo.list_rows("team", filters={"name; DROP TABLE teams": "x"})
    with refused("order_unknown", InputError):
        repo.list_rows("team", order_by="name; DROP TABLE teams")


def test_get_many_batches(repo: Repository, setup3: dict) -> None:
    test_ids = [int(test_team["id"]) for test_team in setup3["teams"]]
    test_found = repo.get_many("team", test_ids)
    assert sorted(test_found) == sorted(test_ids)
    assert repo.get_many("team", []) == {}


def test_mutations_are_audited(repo: Repository, league: dict) -> None:
    repo.update("league", int(league["id"]), {"country": "Exampleland"}, actor=ACTOR, at=AT)
    test_rows = repo.store.query("SELECT action, actor FROM audit_log ORDER BY id")
    assert [(test_row["action"], test_row["actor"]) for test_row in test_rows] == [
        ("create", ACTOR), ("update", ACTOR),
    ]
    test_ok, test_count, _ = repo.store.verify_audit_chain()
    assert test_ok and test_count == 2


def test_update_missing_row_refused(repo: Repository) -> None:
    with refused("not_found"):
        repo.update("league", 4242, {"country": "X"}, actor=ACTOR, at=AT)


def test_team_defaults_applied(repo: Repository, setup: dict) -> None:
    test_division = setup["division"]
    assert test_division["match_minutes"] == 90
    test_team = make_team(repo, int(test_division["id"]), "Echo")
    assert test_team["status"] == "active"
    assert test_team["registered_players"] is None


def test_transition_same_and_invalid_refused(repo: Repository, setup: dict, alpha: dict) -> None:
    with refused("transition_same"):
        repo.transition("team", int(alpha["id"]), "active", actor=ACTOR, at=AT)
    with refused("status_unknown", InputError):
        repo.transition("team", int(alpha["id"]), "banana", actor=ACTOR, at=AT)


def test_domain_managed_transition_refused_generically(repo: Repository, setup: dict,
    fixture: dict,) -> None:
    with refused("domain_managed_transition"):
        repo.transition("fixture", int(fixture["id"]), "played", actor=ACTOR, at=AT)
    test_moved = repo.domain_transition("fixture", int(fixture["id"]), "confirmed", ACTOR, AT
    )
    assert test_moved["status"] == "confirmed"


def test_list_filters_order_and_limit(repo: Repository) -> None:
    test_setup = league_setup(repo, ("Charlie", "Alpha", "Bravo"))
    test_rows = repo.list_rows(
        "team", filters={"division_id": int(test_setup["division"]["id"])},
        order_by="name",
    )
    assert [test_row["name"] for test_row in test_rows] == ["Alpha", "Bravo", "Charlie"]
    test_limited = repo.list_rows("team", order_by="name", limit=2)
    assert [test_row["name"] for test_row in test_limited] == ["Alpha", "Bravo"]
    with refused("filter_unknown", InputError):
        repo.list_rows("team", filters={"bogus": 1})
    with refused("order_unknown", InputError):
        repo.list_rows("team", order_by="name; DROP TABLE teams")
    assert repo.count("team") == 3
    assert repo.count("team", status="active") == 3
    assert repo.count("team", status="archived") == 0


def test_find_by_id_and_missing(repo: Repository, setup: dict, alpha: dict) -> None:
    test_found = repo.find("team", int(alpha["id"]))
    assert test_found is not None and test_found["name"] == "Alpha"
    assert repo.find("team", 4242) is None
    with refused("not_found"):
        repo.get("team", 4242)


def test_require_optional_allows_none_and_existing(
        repo: Repository, setup: dict, alpha: dict) -> None:
    repo.require_optional("team", None)
    repo.require_optional("team", int(alpha["id"]))
    repo.require_optional("venue", None)
    with refused("not_found", message="team 4242"):
        repo.require_optional("team", 4242)
    with refused("not_found", message="venue 4242"):
        repo.require_optional("venue", 4242)


def test_atomic_sweeps_register_one_action_each() -> None:
    from seasonline import cli_handlers  # noqa: F401  (register actions)
    from seasonline.repository import ATOMIC_ACTIONS

    assert ATOMIC_ACTIONS["generate_round_robin"].endswith(
        "generate_round_robin")
    assert ATOMIC_ACTIONS["refresh_documents"].endswith("refresh_documents")
    assert ATOMIC_ACTIONS["refresh_suspensions"].endswith(
        "refresh_suspensions")
    assert ATOMIC_ACTIONS["apply_late_fees"].endswith("apply_late_fees")


def test_reference_lifecycles_refuse_backwards_moves(repo: Repository, league: dict) -> None:
    repo.transition("league", int(league["id"]), "archived", actor=ACTOR, at=AT)
    with refused("transition_invalid"):
        repo.transition("league", int(league["id"]), "active", actor=ACTOR, at=AT)


def test_declared_transition_maps_cover_every_status() -> None:
    from seasonline.specs import all_entities

    for entity in all_entities():
        if entity.transitions:
            assert set(entity.transitions) == set(entity.statuses), entity.name
            for targets in entity.transitions.values():
                assert set(targets) <= set(entity.statuses), entity.name
        if not entity.domain_managed:
            assert entity.transitions, entity.name
