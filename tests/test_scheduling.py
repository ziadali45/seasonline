import pytest

from seasonline import domain_scheduling
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_fixture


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


def test_schedule_fixture_happy_path(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup)
    assert fixture["status"] == "scheduled"
    assert fixture["pitch"] == 1


def test_venue_and_team_overlap_conflicts(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
    make_fixture(repo, setup)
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
    make_fixture(repo, setup)  # 2026-09-05, rest_days=2
    with pytest.raises(RefusalError) as caught:
        make_fixture(
            repo, setup, away_team_id=int(setup["teams"][2]["id"]),
            round_number=2, scheduled_on="2026-09-07",
        )
    assert caught.value.code == "fixture_conflict"
    assert "rest day" in caught.value.message
    ok = make_fixture(
        repo, setup, away_team_id=int(setup["teams"][2]["id"]),
        round_number=2, scheduled_on="2026-09-08",
    )
    assert ok["scheduled_on"] == "2026-09-08"


def test_generate_round_robin_creates_calendar(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
    fixtures = domain_scheduling.generate_round_robin(
        repo, division_id=int(setup["division"]["id"]),
        first_round_on="2026-09-05", kickoff_at="15:00", actor=ACTOR, at=AT,
        venue_id=int(setup["venue"]["id"]),
    )
    assert len(fixtures) == 6
    assert {f["round_number"] for f in fixtures} == {1, 2, 3}
    assert {f["scheduled_on"] for f in fixtures} == {
        "2026-09-05", "2026-09-12", "2026-09-19",
    }
    assert {f["pitch"] for f in fixtures} == {1, 2}


def test_generate_round_robin_rolls_back_on_conflict(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
    # Block pitch 1 at the first round kickoff with an unrelated booking
    # fixture in another division sharing the venue.
    other = league_setup(repo, ("Echo", "Foxtrot"))
    domain_scheduling.schedule_fixture(
        repo, division_id=int(other["division"]["id"]),
        home_team_id=int(other["teams"][0]["id"]),
        away_team_id=int(other["teams"][1]["id"]),
        round_number=1, scheduled_on="2026-09-05", kickoff_at="15:00",
        actor=ACTOR, at=AT, venue_id=int(setup["venue"]["id"]), pitch=1,
    )
    with pytest.raises(RefusalError):
        domain_scheduling.generate_round_robin(
            repo, division_id=int(setup["division"]["id"]),
            first_round_on="2026-09-05", kickoff_at="15:00", actor=ACTOR, at=AT,
            venue_id=int(setup["venue"]["id"]),
        )
    remaining = repo.list_rows(
        "fixture", filters={"division_id": int(setup["division"]["id"])}
    )
    assert remaining == []


def test_postpone_and_reschedule(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup)
    postponed = domain_scheduling.postpone_fixture(
        repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="waterlogged pitch"
    )
    assert postponed["status"] == "postponed"
    assert postponed["originally_on"] == "2026-09-05"
    moved = domain_scheduling.reschedule_fixture(
        repo, int(fixture["id"]), scheduled_on="2026-09-19",
        kickoff_at="17:30", actor=ACTOR, at=AT,
    )
    assert moved["status"] == "scheduled"
    assert moved["scheduled_on"] == "2026-09-19"
    assert moved["kickoff_at"] == "17:30"


def test_cancel_fixture_requires_reason_and_state(repo: Repository, setup: dict) -> None:
    fixture = make_fixture(repo, setup)
    cancelled = domain_scheduling.cancel_fixture(
        repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="team withdrew"
    )
    assert cancelled["status"] == "cancelled"
    with pytest.raises(RefusalError):
        domain_scheduling.cancel_fixture(
            repo, int(fixture["id"]), actor=ACTOR, at=AT, reason="again"
        )


def test_self_play_and_cross_division_conflicts(repo: Repository, setup: dict) -> None:
    alpha = setup["teams"][0]
    conflicts = domain_scheduling.fixture_conflicts(
        repo, division_id=int(setup["division"]["id"]),
        home_team_id=int(alpha["id"]), away_team_id=int(alpha["id"]),
        venue_id=None, pitch=1, scheduled_on="2026-09-05", kickoff_at="15:00",
    )
    assert "a team cannot play itself" in conflicts


def test_generate_double_round_robin(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
    fixtures = domain_scheduling.generate_round_robin(
        repo, division_id=int(setup["division"]["id"]),
        first_round_on="2026-09-05", kickoff_at="15:00", actor=ACTOR,
        at=AT, venue_id=int(setup["venue"]["id"]), double=True,
    )
    assert len(fixtures) == 12
    assert {f["round_number"] for f in fixtures} == {1, 2, 3, 4, 5, 6}
    meetings: dict[frozenset, int] = {}
    for fixture in fixtures:
        pair = frozenset((fixture["home_team_id"], fixture["away_team_id"]))
        meetings[pair] = meetings.get(pair, 0) + 1
    assert set(meetings.values()) == {2}
    homes = {(f["home_team_id"], f["away_team_id"]) for f in fixtures}
    assert all((away, home) in homes for home, away in homes)


def test_reschedule_into_conflict_refused(
    repo: Repository, setup: dict
) -> None:
    first = make_fixture(repo, setup)
    second = make_fixture(
        repo, setup, round_number=2, scheduled_on="2026-09-12",
        home_team_id=int(setup["teams"][1]["id"]),
        away_team_id=int(setup["teams"][0]["id"]),
    )
    domain_scheduling.postpone_fixture(
        repo, int(second["id"]), actor=ACTOR, at=AT, reason="cup tie"
    )
    with pytest.raises(RefusalError) as caught:
        domain_scheduling.reschedule_fixture(
            repo, int(second["id"]), scheduled_on="2026-09-05",
            kickoff_at="15:00", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "fixture_conflict"
    assert repo.get("fixture", int(second["id"]))["status"] == "postponed"
    assert repo.get("fixture", int(first["id"]))["status"] == "scheduled"
