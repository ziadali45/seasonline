import pytest

from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_league, make_team


def test_create_get_list_round_trip(repo: Repository) -> None:
    league = make_league(repo)
    assert league["status"] == "active"
    assert repo.get("league", int(league["id"]))["code"] == league["code"]
    assert repo.count("league") == 1
    assert [row["code"] for row in repo.list_rows("league")] == [league["code"]]


def test_unknown_and_derived_fields_refused(repo: Repository, setup: dict) -> None:
    with pytest.raises(InputError) as unknown:
        repo.create("league", {"name": "X", "code": "X", "nope": 1},
                    actor=ACTOR, at=AT)
    assert unknown.value.code == "unknown_field"
    team = setup["teams"][0]
    with pytest.raises(InputError) as derived:
        repo.update("team", int(team["id"]), {"points": 99}, actor=ACTOR, at=AT)
    assert derived.value.code == "derived_field"


def test_required_choice_range_and_ref_validation(repo: Repository) -> None:
    with pytest.raises(InputError):
        repo.create("league", {"code": "X"}, actor=ACTOR, at=AT)
    with pytest.raises(InputError) as choice:
        repo.create("league", {"name": "X", "code": "X", "sport": "curling"},
                    actor=ACTOR, at=AT)
    assert choice.value.code == "field_choice"
    with pytest.raises(RefusalError) as ref:
        repo.create("season", {
            "league_id": 999, "name": "S", "starts_on": "2026-09-01",
            "ends_on": "2027-05-01", "registration_opens_on": "2026-07-01",
            "registration_closes_on": "2026-08-01",
        }, actor=ACTOR, at=AT)
    assert ref.value.code == "reference_missing"


def test_unique_violation_is_typed(repo: Repository) -> None:
    first = make_league(repo)
    with pytest.raises(RefusalError) as caught:
        make_league(repo, name="Other", code=first["code"])
    assert caught.value.code == "unique_violation"


def test_transition_lifecycle_and_domain_managed(repo: Repository) -> None:
    league = make_league(repo)
    updated = repo.transition("league", int(league["id"]), "suspended",
                              actor=ACTOR, at=AT)
    assert updated["status"] == "suspended"
    with pytest.raises(RefusalError):
        repo.transition("league", int(league["id"]), "suspended", actor=ACTOR, at=AT)
    setup = league_setup(repo, ("Gamma", "Delta"))
    division = setup["division"]
    fixture = repo.create("fixture", {
        "division_id": division["id"], "home_team_id": setup["teams"][0]["id"],
        "away_team_id": setup["teams"][1]["id"], "round_number": 1,
        "scheduled_on": "2026-09-05", "kickoff_at": "15:00",
    }, actor=ACTOR, at=AT, status="scheduled")
    with pytest.raises(RefusalError) as managed:
        repo.transition("fixture", int(fixture["id"]), "played", actor=ACTOR, at=AT)
    assert managed.value.code == "domain_managed_transition"


def test_list_filters_allowlisted(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma"))
    division_id = int(setup["division"]["id"])
    rows = repo.list_rows("team", filters={"division_id": division_id,
                                           "name__gt": "Alpha"}, order_by="name")
    assert [row["name"] for row in rows] == ["Beta", "Gamma"]
    with pytest.raises(InputError):
        repo.list_rows("team", filters={"name; DROP TABLE teams": "x"})
    with pytest.raises(InputError):
        repo.list_rows("team", order_by="name; DROP TABLE teams")


def test_get_many_batches(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma"))
    ids = [int(team["id"]) for team in setup["teams"]]
    found = repo.get_many("team", ids)
    assert sorted(found) == sorted(ids)
    assert repo.get_many("team", []) == {}


def test_mutations_are_audited(repo: Repository) -> None:
    league = make_league(repo)
    repo.update("league", int(league["id"]), {"country": "Exampleland"},
                actor=ACTOR, at=AT)
    rows = repo.store.query("SELECT action, actor FROM audit_log ORDER BY id")
    assert [(row["action"], row["actor"]) for row in rows] == [
        ("create", ACTOR), ("update", ACTOR),
    ]
    ok, count, _ = repo.store.verify_audit_chain()
    assert ok and count == 2


def test_update_missing_row_refused(repo: Repository) -> None:
    with pytest.raises(RefusalError) as caught:
        repo.update("league", 4242, {"country": "X"}, actor=ACTOR, at=AT)
    assert caught.value.code == "not_found"


def test_team_defaults_applied(repo: Repository, setup: dict) -> None:
    division = setup["division"]
    assert division["match_minutes"] == 90
    team = make_team(repo, int(division["id"]), "Echo")
    assert team["status"] == "active"
    assert team["registered_players"] is None


def test_transition_same_and_invalid_refused(
    repo: Repository, setup: dict
) -> None:
    team = setup["teams"][0]
    with pytest.raises(RefusalError) as caught:
        repo.transition("team", int(team["id"]), "active",
                        actor=ACTOR, at=AT)
    assert caught.value.code == "transition_same"
    with pytest.raises(InputError) as caught:
        repo.transition("team", int(team["id"]), "banana",
                        actor=ACTOR, at=AT)
    assert caught.value.code == "status_unknown"


def test_domain_managed_transition_refused_generically(
    repo: Repository, setup: dict
) -> None:
    from tests.factories import make_fixture

    fixture = make_fixture(repo, setup)
    with pytest.raises(RefusalError) as caught:
        repo.transition("fixture", int(fixture["id"]), "played",
                        actor=ACTOR, at=AT)
    assert caught.value.code == "domain_managed_transition"
    moved = repo.domain_transition(
        "fixture", int(fixture["id"]), "confirmed", ACTOR, AT
    )
    assert moved["status"] == "confirmed"


def test_list_filters_order_and_limit(repo: Repository) -> None:
    setup = league_setup(repo, ("Charlie", "Alpha", "Bravo"))
    rows = repo.list_rows(
        "team", filters={"division_id": int(setup["division"]["id"])},
        order_by="name",
    )
    assert [row["name"] for row in rows] == ["Alpha", "Bravo", "Charlie"]
    limited = repo.list_rows("team", order_by="name", limit=2)
    assert [row["name"] for row in limited] == ["Alpha", "Bravo"]
    with pytest.raises(InputError):
        repo.list_rows("team", filters={"bogus": 1})
    with pytest.raises(InputError):
        repo.list_rows("team", order_by="name; DROP TABLE teams")
    assert repo.count("team") == 3
    assert repo.count("team", status="active") == 3
    assert repo.count("team", status="archived") == 0


def test_find_by_id_and_missing(repo: Repository, setup: dict) -> None:
    alpha = setup["teams"][0]
    found = repo.find("team", int(alpha["id"]))
    assert found is not None and found["name"] == "Alpha"
    assert repo.find("team", 4242) is None
    with pytest.raises(RefusalError) as caught:
        repo.get("team", 4242)
    assert caught.value.code == "not_found"
