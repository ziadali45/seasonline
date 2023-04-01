import pytest

from seasonline import domain_results, domain_standings
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR, AT, league_setup, make_fixture, make_player, register_approved,
)


def test_record_result_updates_fixture_and_table(repo: Repository) -> None:
    setup = league_setup(repo)
    fixture = make_fixture(repo, setup)
    result = domain_results.record_result(
        repo, int(fixture["id"]), home_score=3, away_score=1,
        recorded_on="2026-09-05", actor=ACTOR, at=AT, attendance=250,
        home_half_score=2, away_half_score=0,
    )
    assert result["status"] == "recorded"
    updated = repo.get("fixture", int(fixture["id"]))
    assert updated["status"] == "played"
    assert (updated["home_score"], updated["away_score"]) == (3, 1)
    table = domain_standings.standings(
        repo, int(setup["division"]["id"]), as_of="2026-09-06"
    )
    assert table[0]["team"] == "Alpha" and table[0]["points"] == 3
    assert table[0]["form"] == "W" and table[1]["form"] == "L"


def test_result_refusals(repo: Repository) -> None:
    setup = league_setup(repo)
    fixture = make_fixture(repo, setup)
    with pytest.raises(InputError) as caught:
        domain_results.record_result(
            repo, int(fixture["id"]), home_score=-1, away_score=0,
            recorded_on="2026-09-05", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "score_negative"
    with pytest.raises(InputError) as caught:
        domain_results.record_result(
            repo, int(fixture["id"]), home_score=1, away_score=0,
            recorded_on="2026-09-05", actor=ACTOR, at=AT, home_half_score=2,
        )
    assert caught.value.code == "half_score"
    with pytest.raises(RefusalError) as caught:
        domain_results.record_result(
            repo, int(fixture["id"]), home_score=1, away_score=0,
            recorded_on="2026-09-04", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "result_before_fixture"
    domain_results.record_result(
        repo, int(fixture["id"]), home_score=1, away_score=0,
        recorded_on="2026-09-05", actor=ACTOR, at=AT,
    )
    with pytest.raises(RefusalError) as caught:
        domain_results.record_result(
            repo, int(fixture["id"]), home_score=2, away_score=0,
            recorded_on="2026-09-05", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "fixture_not_playable"


def test_verify_dispute_void_replay(repo: Repository) -> None:
    setup = league_setup(repo)
    fixture = make_fixture(repo, setup)
    result = domain_results.record_result(
        repo, int(fixture["id"]), home_score=2, away_score=2,
        recorded_on="2026-09-05", actor=ACTOR, at=AT,
    )
    verified = domain_results.verify_result(repo, int(result["id"]), actor=ACTOR, at=AT)
    assert verified["status"] == "verified"
    disputed = domain_results.dispute_result(
        repo, int(result["id"]), actor=ACTOR, at=AT, reason="score disputed"
    )
    assert disputed["status"] == "disputed"
    voided = domain_results.void_result(
        repo, int(result["id"]), actor=ACTOR, at=AT, reason="match to be replayed"
    )
    assert voided["status"] == "void"
    replay = repo.get("fixture", int(fixture["id"]))
    assert replay["status"] == "scheduled"
    assert replay["home_score"] is None and replay["away_score"] is None
    table = domain_standings.standings(
        repo, int(setup["division"]["id"]), as_of="2026-09-06"
    )
    assert all(row["played"] == 0 for row in table)


def test_forfeit_uses_season_scores(repo: Repository) -> None:
    setup = league_setup(repo)
    fixture = make_fixture(repo, setup)
    result = domain_results.forfeit_fixture(
        repo, int(fixture["id"]),
        forfeiting_team_id=int(setup["teams"][1]["id"]),
        recorded_on="2026-09-05", actor=ACTOR, at=AT,
        reason="Beta failed to field a team",
    )
    # Season defaults: forfeit win 3-0 to the non-forfeiting team.
    assert (result["home_score"], result["away_score"]) == (3, 0)
    assert result["status"] == "verified"
    assert repo.get("fixture", int(fixture["id"]))["status"] == "forfeited"
    table = domain_standings.standings(
        repo, int(setup["division"]["id"]), as_of="2026-09-06"
    )
    assert table[0]["team"] == "Alpha" and table[0]["points"] == 3


def test_forfeit_refuses_outside_team(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma"))
    fixture = make_fixture(repo, setup)
    with pytest.raises(RefusalError) as caught:
        domain_results.forfeit_fixture(
            repo, int(fixture["id"]),
            forfeiting_team_id=int(setup["teams"][2]["id"]),
            recorded_on="2026-09-05", actor=ACTOR, at=AT, reason="no show",
        )
    assert caught.value.code == "forfeit_team"


def test_abandon_fixture(repo: Repository) -> None:
    setup = league_setup(repo)
    fixture = make_fixture(repo, setup)
    abandoned = domain_results.abandon_fixture(
        repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="floodlight failure"
    )
    assert abandoned["status"] == "abandoned"
    with pytest.raises(RefusalError):
        domain_results.abandon_fixture(
            repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="again"
        )


def test_match_event_requires_registered_player(repo: Repository) -> None:
    setup = league_setup(repo)
    alpha = setup["teams"][0]
    scorer = make_player(repo, "Alex Star")
    register_approved(repo, int(scorer["id"]), int(alpha["id"]))
    fixture = make_fixture(repo, setup)
    event = domain_results.record_event(
        repo, int(fixture["id"]), team_id=int(alpha["id"]),
        event_type="goal", minute=23, actor=ACTOR, at=AT,
        player_id=int(scorer["id"]),
    )
    assert event["minute"] == 23
    stranger = make_player(repo, "Unregistered Player")
    with pytest.raises(RefusalError) as caught:
        domain_results.record_event(
            repo, int(fixture["id"]), team_id=int(alpha["id"]),
            event_type="goal", minute=40, actor=ACTOR, at=AT,
            player_id=int(stranger["id"]),
        )
    assert caught.value.code == "event_player_unregistered"
    with pytest.raises(RefusalError) as caught:
        domain_results.record_event(
            repo, int(fixture["id"]),
            team_id=int(setup["teams"][1]["id"]) + 999,
            event_type="goal", minute=40, actor=ACTOR, at=AT,
        )
    assert caught.value.code == "event_team"
