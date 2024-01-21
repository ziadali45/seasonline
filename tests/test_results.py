
from seasonline import domain_results, domain_standings
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    abandon_fixture,
    dispute_result,
    forfeit_fixture,
    make_fixture,
    make_player,
    record_result,
    refused,
    register_approved,
    table_for,
    verify_result,
    void_result,
)


def test_record_result_updates_fixture_and_table(repo: Repository, setup: dict,
        fixture: dict) -> None:
    result = record_result(
        repo, fixture, 3, 1, attendance=250, home_half_score=2, away_half_score=0)
    assert result["status"] == "recorded"
    updated = repo.get("fixture", int(fixture["id"]))
    assert updated["status"] == "played"
    assert (updated["home_score"], updated["away_score"]) == (3, 1)
    table = table_for(repo, setup)
    assert table[0]["team"] == "Alpha" and table[0]["points"] == 3
    assert table[0]["form"] == "W" and table[1]["form"] == "L"


def test_result_refusals(repo: Repository, setup: dict, fixture: dict) -> None:
    with refused("score_negative", InputError):
        record_result(repo, fixture, -1, 0)
    with refused("half_score", InputError):
        record_result(repo, fixture, 1, 0, home_half_score=2)
    with refused("result_before_fixture"):
        record_result(repo, fixture, 1, 0, recorded_on="2026-09-04")
    record_result(repo, fixture, 1, 0)
    with refused("fixture_not_playable"):
        record_result(repo, fixture, 2, 0)


def test_verify_dispute_void_replay(repo: Repository, setup: dict, fixture: dict) -> None:
    result = record_result(repo, fixture, 2, 2)
    verified = verify_result(repo, result)
    assert verified["status"] == "verified"
    disputed = dispute_result(repo, result, "score disputed")
    assert disputed["status"] == "disputed"
    voided = void_result(repo, result, "match to be replayed")
    assert voided["status"] == "void"
    replay = repo.get("fixture", int(fixture["id"]))
    assert replay["status"] == "scheduled"
    assert replay["home_score"] is None and replay["away_score"] is None
    table = table_for(repo, setup)
    assert all(row["played"] == 0 for row in table)


def test_forfeit_uses_season_scores(repo: Repository, setup: dict, fixture: dict) -> None:
    result = forfeit_fixture(repo, fixture, setup["teams"][1],
                             reason="Beta failed to field a team")
    # Season defaults: forfeit win 3-0 to the non-forfeiting team.
    assert (result["home_score"], result["away_score"]) == (3, 0)
    assert result["status"] == "verified"
    assert repo.get("fixture", int(fixture["id"]))["status"] == "forfeited"
    table = table_for(repo, setup)
    assert table[0]["team"] == "Alpha" and table[0]["points"] == 3


def test_forfeit_refuses_outside_team(repo: Repository, setup3: dict) -> None:
    fixture = make_fixture(repo, setup3)
    with refused("forfeit_team"):
        forfeit_fixture(repo, fixture, setup3["teams"][2], reason="no show")


def test_abandon_fixture(repo: Repository, setup: dict, fixture: dict) -> None:
    abandoned = abandon_fixture(repo, fixture, "floodlight failure")
    assert abandoned["status"] == "abandoned"
    with refused("fixture_not_abandonable"):
        abandon_fixture(repo, fixture, "again")


def test_match_event_requires_registered_player(repo: Repository, setup: dict,
        fixture: dict, alpha: dict) -> None:
    scorer = make_player(repo, "Alex Star")
    register_approved(repo, int(scorer["id"]), int(alpha["id"]))
    event = domain_results.record_event(
        repo, int(fixture["id"]), team_id=int(alpha["id"]),
        event_type="goal", minute=23, actor=ACTOR, at=AT,
        player_id=int(scorer["id"]),
    )
    assert event["minute"] == 23
    stranger = make_player(repo, "Unregistered Player")
    with refused("event_player_unregistered"):
        domain_results.record_event(
            repo, int(fixture["id"]), team_id=int(alpha["id"]),
            event_type="goal", minute=40, actor=ACTOR, at=AT,
            player_id=int(stranger["id"]),
        )
    with refused("event_team"):
        domain_results.record_event(
            repo, int(fixture["id"]),
            team_id=int(setup["teams"][1]["id"]) + 999,
            event_type="goal", minute=40, actor=ACTOR, at=AT,
        )


def test_disputed_result_still_counts_in_table_and_form(
        repo: Repository, setup: dict, fixture: dict) -> None:
    result = record_result(repo, fixture, 3, 1)
    dispute_result(repo, result, "away goal disputed")
    table = table_for(repo, setup)
    assert table[0]["team"] == "Alpha" and table[0]["points"] == 3
    assert table[0]["played"] == 1 and table[1]["played"] == 1
    form = domain_standings.team_form(
        repo, int(setup["teams"][0]["id"]), as_of="2026-09-06"
    )
    assert len(form) == 1 and form[0]["scored"] == 3



def test_transition_from_guard_codes_are_the_verb_codes(
        repo: Repository, setup: dict, fixture: dict) -> None:
    result = record_result(repo, fixture, 4, 2)
    assert verify_result(repo, result)["status"] == "verified"
    # A verified result may still be disputed, exactly once.
    disputed = dispute_result(repo, result, "captain query 7")
    assert disputed["status"] == "disputed"
    with refused("result_not_disputable"):
        dispute_result(repo, result, "second query")
    assert verify_result(repo, disputed)["status"] == "verified"
    with refused("fixture_not_abandonable"):
        abandon_fixture(repo, fixture, "already played")
    audit = repo.store.query(
        "SELECT action FROM audit_log WHERE entity = 'result' ORDER BY id")
    assert [row["action"] for row in audit] == [
        "create", "transition", "transition", "transition"]
