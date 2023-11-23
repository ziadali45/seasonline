"""Bracket seeding and winner advancement over a played division."""

from seasonline import domain_playoffs
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    assert_refusals,
    bracket_rows,
    make_bracket,
    played_division,
    refused,
    seed_bracket,
    slot_winner,
)


def test_seed_order_fold() -> None:
    assert domain_playoffs.seed_order(2) == [1, 2]
    assert domain_playoffs.seed_order(4) == [1, 4, 2, 3]
    assert domain_playoffs.seed_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    assert_refusals([("bracket_size", lambda: domain_playoffs.seed_order(6)),
                     ("bracket_size", lambda: domain_playoffs.seed_order(1))],
                    InputError)


def test_bracket_seeding_from_standings(repo: Repository) -> None:
    setup = played_division(repo)
    bracket = make_bracket(repo, setup)
    assert bracket["slots_total"] == 3
    assert len(seed_bracket(repo, bracket)) == 2
    semis = bracket_rows(repo, bracket, round_name="semi-final")
    assert [(row["home_team"], row["away_team"]) for row in semis] == [
        ("Alpha", "Delta"), ("Beta", "Gamma")]


def test_winner_advances_to_champion(repo: Repository) -> None:
    setup = played_division(repo)
    bracket = make_bracket(repo, setup)
    filled = seed_bracket(repo, bracket)
    alpha, beta = setup["teams"][0], setup["teams"][1]
    first = slot_winner(repo, filled[0], alpha)
    assert first["champion_team_id"] is None
    assert first["advanced_to"]["home_team_id"] == alpha["id"]
    final = slot_winner(repo, filled[1], beta)["advanced_to"]
    assert final["status"] == "seeded" and final["away_team_id"] == beta["id"]
    outcome = slot_winner(repo, final, alpha)
    assert outcome["champion_team_id"] == alpha["id"]
    assert repo.get("playoff-bracket", int(bracket["id"]))["status"] == "complete"


def test_slot_winner_refusals(repo: Repository) -> None:
    setup = played_division(repo)
    bracket = make_bracket(repo, setup, name="Cup")
    filled = seed_bracket(repo, bracket)
    with refused("slot_winner"):
        slot_winner(repo, filled[0], setup["teams"][2])
    with refused("bracket_entrants", InputError):
        make_bracket(repo, setup, name="Bad", seeds=1)
