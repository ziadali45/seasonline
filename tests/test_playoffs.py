import pytest

from seasonline import domain_playoffs, domain_results, domain_scheduling
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup


def test_seed_order_fold() -> None:
    assert domain_playoffs.seed_order(2) == [1, 2]
    assert domain_playoffs.seed_order(4) == [1, 4, 2, 3]
    assert domain_playoffs.seed_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    with pytest.raises(InputError):
        domain_playoffs.seed_order(6)
    with pytest.raises(InputError):
        domain_playoffs.seed_order(1)


def _played_division(repo: Repository) -> dict:
    """Four teams, Alpha top, then Beta, Gamma, Delta by construction."""
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma", "Delta"))
    fixtures = domain_scheduling.generate_round_robin(
        repo, division_id=int(setup["division"]["id"]),
        first_round_on="2026-09-05", kickoff_at="15:00", actor=ACTOR, at=AT,
        venue_id=int(setup["venue"]["id"]),
    )
    strength = {int(team["id"]): 4 - index
                for index, team in enumerate(setup["teams"])}
    for fixture in fixtures:
        home = strength[int(fixture["home_team_id"])]
        away = strength[int(fixture["away_team_id"])]
        domain_results.record_result(
            repo, int(fixture["id"]), home_score=home, away_score=away,
            recorded_on=str(fixture["scheduled_on"]), actor=ACTOR, at=AT,
        )
    return setup


def test_bracket_seeding_from_standings(repo: Repository) -> None:
    setup = _played_division(repo)
    bracket = domain_playoffs.create_bracket(
        repo, division_id=int(setup["division"]["id"]), name="Championship",
        seeds=4, actor=ACTOR, at=AT,
    )
    assert bracket["slots_total"] == 3
    filled = domain_playoffs.seed_bracket(
        repo, int(bracket["id"]), as_of="2026-10-01", actor=ACTOR, at=AT
    )
    assert len(filled) == 2
    view = domain_playoffs.bracket_view(repo, int(bracket["id"]))
    semis = [row for row in view if row["round_name"] == "semi-final"]
    assert [(row["home_team"], row["away_team"]) for row in semis] == [
        ("Alpha", "Delta"), ("Beta", "Gamma"),
    ]


def test_winner_advances_to_champion(repo: Repository) -> None:
    setup = _played_division(repo)
    bracket = domain_playoffs.create_bracket(
        repo, division_id=int(setup["division"]["id"]), name="Championship",
        seeds=4, actor=ACTOR, at=AT,
    )
    filled = domain_playoffs.seed_bracket(
        repo, int(bracket["id"]), as_of="2026-10-01", actor=ACTOR, at=AT
    )
    alpha, beta = setup["teams"][0], setup["teams"][1]
    first = domain_playoffs.record_slot_winner(
        repo, int(filled[0]["id"]), winner_team_id=int(alpha["id"]),
        actor=ACTOR, at=AT,
    )
    assert first["champion_team_id"] is None
    assert first["advanced_to"]["home_team_id"] == alpha["id"]
    second = domain_playoffs.record_slot_winner(
        repo, int(filled[1]["id"]), winner_team_id=int(beta["id"]),
        actor=ACTOR, at=AT,
    )
    final = second["advanced_to"]
    assert final["status"] == "seeded"
    assert final["away_team_id"] == beta["id"]
    outcome = domain_playoffs.record_slot_winner(
        repo, int(final["id"]), winner_team_id=int(alpha["id"]),
        actor=ACTOR, at=AT,
    )
    assert outcome["champion_team_id"] == alpha["id"]
    assert repo.get("playoff-bracket", int(bracket["id"]))["status"] == "complete"


def test_slot_winner_refusals(repo: Repository) -> None:
    setup = _played_division(repo)
    bracket = domain_playoffs.create_bracket(
        repo, division_id=int(setup["division"]["id"]), name="Cup",
        seeds=4, actor=ACTOR, at=AT,
    )
    filled = domain_playoffs.seed_bracket(
        repo, int(bracket["id"]), as_of="2026-10-01", actor=ACTOR, at=AT
    )
    gamma = setup["teams"][2]
    with pytest.raises(RefusalError) as caught:
        domain_playoffs.record_slot_winner(
            repo, int(filled[0]["id"]), winner_team_id=int(gamma["id"]),
            actor=ACTOR, at=AT,
        )
    assert caught.value.code == "slot_winner"
    with pytest.raises(InputError):
        domain_playoffs.create_bracket(
            repo, division_id=int(setup["division"]["id"]), name="Bad",
            seeds=6, actor=ACTOR, at=AT,
        )
