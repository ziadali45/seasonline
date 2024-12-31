"""Bracket summary progression: alive, eliminated, pending, champion."""

from seasonline.repository import Repository
from tests.factories import (
    bracket_summary,
    complete_playoff,
    make_bracket,
    played_division,
    seed_bracket,
    seeded_playoff,
    slot_winner,
)


def test_summary_tracks_progression_to_champion(repo: Repository) -> None:
    setup, bracket, semis = seeded_playoff(repo, name="Summary Cup", third_place=True)
    opening = bracket_summary(repo, bracket)
    assert opening["alive"] == ["Alpha", "Beta", "Delta", "Gamma"]
    assert opening["eliminated"] == [] and opening["champion"] is None
    assert len(opening["pending"]) == 2
    slot_winner(repo, semis[0], setup["teams"][0])
    final = slot_winner(repo, semis[1], setup["teams"][1])["advanced_to"]
    midway = bracket_summary(repo, bracket)
    assert midway["alive"] == ["Alpha", "Beta"]
    assert midway["eliminated"] == ["Delta", "Gamma"]
    assert [row["round_name"] for row in midway["pending"]] == [ "final", "third-place"]
    slot_winner(repo, final, setup["teams"][0])
    done = bracket_summary(repo, bracket)
    assert done["champion"] == "Alpha" and done["third_place"] is None
    assert done["slots_decided"] == 3 and done["slots_total"] == 4


def test_summary_counts_byes_without_eliminating(repo: Repository) -> None:
    bye_setup = played_division(repo)
    bracket = make_bracket(repo, bye_setup, seeds=3, name="Bye Summary")
    seed_bracket(repo, bracket)
    view = bracket_summary(repo, bracket)
    assert view["alive"] == ["Alpha", "Beta", "Gamma"]
    opening_round = view["rounds"][0]
    assert opening_round["round_name"] == "semi-final"
    assert opening_round["byes"] == 1 and opening_round["decided"] == 1


def test_summary_of_completed_bracket(repo: Repository) -> None:
    _setup, bracket = complete_playoff(repo, name="Done Cup", winner_index=1)
    view = bracket_summary(repo, bracket)
    assert view["status"] == "complete" and view["champion"] == "Beta"
    assert view["pending"] == [] and view["alive"] == ["Beta"]


def test_progression_audit_board_on_live_bracket(repo: Repository) -> None:
    from seasonline.playoff_summary import bracket_progression_audit

    _setup, bracket = complete_playoff(repo, name="Audit Cup", winner_index=0)
    board = bracket_progression_audit(repo, int(bracket["id"]))
    assert board["sound"] is True and board["findings"] == []
    assert board["champion"] == "Alpha" and board["status"] == "complete"
    assert board["completion_basis_points"] == 10000
    assert board["pending"] == 0 and board["slots"] == board["decided"]


def test_progression_audit_board_mid_bracket(repo: Repository) -> None:
    from seasonline.playoff_summary import bracket_progression_audit

    _setup, bracket, _semis = seeded_playoff(repo, name="Mid Audit Cup")
    board = bracket_progression_audit(repo, int(bracket["id"]))
    assert board["sound"] is True and board["champion"] is None
    assert board["pending"] == 2 and board["decided"] == 0
    assert board["completion_basis_points"] == 0


def test_aggregate_board_lists_unverifiable_decided_slots(repo: Repository) -> None:
    from seasonline.playoff_summary import bracket_aggregate_board

    _setup, bracket = complete_playoff(repo, name="Board Cup", winner_index=0)
    board = bracket_aggregate_board(repo, int(bracket["id"]))
    assert board["decided_slots"] == 3 and board["ties"] == 0
    assert board["verified"] == 0 and board["sound"] is False
    assert len(board["unverifiable"]) == 3
    assert all(entry.startswith("no_fixture:") for entry in board["unverifiable"])


def test_champion_path_board_and_undecided_refusal(repo: Repository) -> None:
    from seasonline.errors import RefusalError
    from seasonline.playoff_summary import bracket_champion_path
    from tests.factories import refused

    _setup, bracket = complete_playoff(repo, name="Path Cup", winner_index=0)
    board = bracket_champion_path(repo, int(bracket["id"]))
    assert board["champion"] == "Alpha" and board["wins"] == 2
    assert [step["round_name"] for step in board["steps"]] == [ "semi-final", "final"]
    assert board["findings"] == []
    _setup2, open_bracket, _semis = seeded_playoff(repo, name="Open Path Cup")
    with refused("champion_undecided", RefusalError):
        bracket_champion_path(repo, int(open_bracket["id"]))


def test_season_cup_completion_board(repo: Repository) -> None:
    from seasonline.playoff_summary import season_cup_completion

    setup, _bracket = complete_playoff(repo, name="Season Cup", winner_index=0)
    board = season_cup_completion( repo, season_id=int(setup["season"]["id"]), as_of="2026-11-01")
    assert board["brackets"] == 1 and board["complete"] == 1
    assert board["all_complete"] is True and board["blockers"] == []
    assert board["cups"][0]["champion"] == "Alpha"
    assert board["cups"][0]["status"] == "complete"
