import pytest

from seasonline import domain_scheduling
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup


def test_round_robin_four_teams() -> None:
    rounds = domain_scheduling.round_robin_rounds([1, 2, 3, 4])
    assert len(rounds) == 3
    pairs = [pair for round_ in rounds for pair in round_]
    assert len(pairs) == 6
    assert len({frozenset(pair) for pair in pairs}) == 6
    for round_ in rounds:
        playing = [team for pair in round_ for team in pair]
        assert sorted(playing) == [1, 2, 3, 4]


def test_round_robin_odd_teams_bye_and_double() -> None:
    rounds = domain_scheduling.round_robin_rounds([1, 2, 3, 4, 5])
    assert len(rounds) == 5
    assert all(len(round_) == 2 for round_ in rounds)
    double = domain_scheduling.round_robin_rounds([1, 2, 3, 4], double=True)
    assert len(double) == 6
    assert double[3] == [(away, home) for home, away in double[0]]


def test_round_robin_refuses_bad_input() -> None:
    with pytest.raises(InputError):
        domain_scheduling.round_robin_rounds([1])
    with pytest.raises(InputError):
        domain_scheduling.round_robin_rounds([1, 1, 2])


def _schedule(repo: Repository, setup: dict, **overrides: object) -> dict:
    alpha, beta = setup["teams"][0], setup["teams"][1]
    args: dict = {
        "division_id": int(setup["division"]["id"]),
        "home_team_id": int(alpha["id"]), "away_team_id": int(beta["id"]),
        "round_number": 1, "scheduled_on": "2026-09-05", "kickoff_at": "15:00",
        "actor": ACTOR, "at": AT, "venue_id": int(setup["venue"]["id"]), "pitch": 1,
    }
    args.update(overrides)
    return domain_scheduling.schedule_fixture(repo, **args)


def test_schedule_fixture_happy_path(repo: Repository) -> None:
    setup = league_setup(repo)
    fixture = _schedule(repo, setup)
    assert fixture["status"] == "scheduled"
    assert fixture["pitch"] == 1


def test_venue_and_team_overlap_conflicts(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
    _schedule(repo, setup)
    gamma, delta = setup["teams"][2], setup["teams"][3]
    conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(setup["division"]["id"]),
        home_team_id=int(gamma["id"]), away_team_id=int(delta["id"]),
        venue_id=int(setup["venue"]["id"]), pitch=1,
        scheduled_on="2026-09-05", kickoff_at="15:30",
    )
    assert any("venue pitch 1" in conflict for conflict in conflicts)
    # Same time, other pitch: clear.
    assert domain_scheduling.fixture_conflicts(
        repo, division_id=int(setup["division"]["id"]),
        home_team_id=int(gamma["id"]), away_team_id=int(delta["id"]),
        venue_id=int(setup["venue"]["id"]), pitch=2,
        scheduled_on="2026-09-05", kickoff_at="15:30",
    ) == []
    # Alpha again at an overlapping time on a free pitch: team clash.
    conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(setup["division"]["id"]),
        home_team_id=int(setup["teams"][0]["id"]), away_team_id=int(gamma["id"]),
        venue_id=int(setup["venue"]["id"]), pitch=2,
        scheduled_on="2026-09-05", kickoff_at="16:00",
    )
    assert any("Alpha already plays" in conflict for conflict in conflicts)


def test_rest_days_rule(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma"))
    _schedule(repo, setup)  # 2026-09-05, rest_days=2
    with pytest.raises(RefusalError) as caught:
        _schedule(
            repo, setup, away_team_id=int(setup["teams"][2]["id"]),
            round_number=2, scheduled_on="2026-09-07",
        )
    assert caught.value.code == "fixture_conflict"
    assert "rest day" in caught.value.message
    ok = _schedule(
        repo, setup, away_team_id=int(setup["teams"][2]["id"]),
        round_number=2, scheduled_on="2026-09-08",
    )
    assert ok["scheduled_on"] == "2026-09-08"
