"""Third-place consolation: semi losers placed, decided, not champion."""

from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    bracket_rows,
    make_bracket,
    played_division,
    refused,
    seed_bracket,
    seeded_playoff,
    slot_winner,
)


def test_semi_losers_feed_third_place_slot(repo: Repository) -> None:
    setup, bracket, semis = seeded_playoff(
        repo, name="Bronze Cup", third_place=True)
    assert bracket["slots_total"] == 4
    slot_winner(repo, semis[0], setup["teams"][0])  # Alpha beats Delta
    bronze = bracket_rows(repo, bracket, round_name="third-place")[0]
    assert (bronze["home_team"], bronze["away_team"]) == ("Delta", None)
    assert bronze["status"] == "empty"
    final = slot_winner(repo, semis[1], setup["teams"][1])["advanced_to"]
    bronze = bracket_rows(repo, bracket, round_name="third-place")[0]
    assert (bronze["home_team"], bronze["away_team"]) == ("Delta", "Gamma")
    assert bronze["status"] == "seeded"
    bronze_result = slot_winner(repo, bronze, setup["teams"][2])
    assert bronze_result["third_place_team_id"] == setup["teams"][2]["id"]
    assert bronze_result["champion_team_id"] is None
    # Deciding third place does not complete the bracket; the final does.
    assert repo.get("playoff-bracket", int(bracket["id"]))["status"] == "active"
    champion = slot_winner(repo, final, setup["teams"][0])
    assert champion["champion_team_id"] == setup["teams"][0]["id"]
    assert repo.get("playoff-bracket", int(bracket["id"]))["status"] == "complete"


def test_third_place_needs_semi_final_field(repo: Repository) -> None:
    tiny_setup = played_division(repo)
    with refused("bracket_third_place", InputError):
        make_bracket(repo, tiny_setup, name="Tiny Bronze", seeds=3,
                     third_place=True)
    plain = make_bracket(repo, tiny_setup, name="Plain Cup")
    plain_semis = seed_bracket(repo, plain)
    slot_winner(repo, plain_semis[0], tiny_setup["teams"][0])
    assert bracket_rows(repo, plain, round_name="third-place") == []
