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
    summary_setup, bracket, semis = seeded_playoff(repo, name="Summary Cup", third_place=True)
    opening = bracket_summary(repo, bracket)
    assert opening["alive"] == ["Alpha", "Beta", "Delta", "Gamma"]
    assert opening["eliminated"] == [] and opening["champion"] is None
    assert len(opening["pending"]) == 2
    slot_winner(repo, semis[0], summary_setup["teams"][0])
    final = slot_winner(repo, semis[1], summary_setup["teams"][1])["advanced_to"]
    midway = bracket_summary(repo, bracket)
    assert midway["alive"] == ["Alpha", "Beta"]
    assert midway["eliminated"] == ["Delta", "Gamma"]
    assert [summary_row["round_name"] for summary_row in midway["pending"]] == [
        "final", "third-place"]
    slot_winner(repo, final, summary_setup["teams"][0])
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
    progression_board = bracket_progression_audit(repo, int(bracket["id"]))
    assert progression_board["sound"] is True and progression_board["findings"] == []
    assert progression_board["champion"] == "Alpha" and progression_board["status"] == "complete"
    assert progression_board["completion_basis_points"] == 10000
    assert progression_board["pending"] == 0
    assert progression_board["slots"] == progression_board["decided"]


def test_progression_audit_board_mid_bracket(repo: Repository) -> None:
    from seasonline.playoff_summary import bracket_progression_audit

    _setup, bracket, _semis = seeded_playoff(repo, name="Mid Audit Cup")
    progression_board = bracket_progression_audit(repo, int(bracket["id"]))
    assert progression_board["sound"] is True and progression_board["champion"] is None
    assert progression_board["pending"] == 2 and progression_board["decided"] == 0
    assert progression_board["completion_basis_points"] == 0


def test_aggregate_board_lists_unverifiable_decided_slots(repo: Repository) -> None:
    from seasonline.playoff_summary import bracket_aggregate_board

    _setup, bracket = complete_playoff(repo, name="Board Cup", winner_index=0)
    aggregate_board = bracket_aggregate_board(repo, int(bracket["id"]))
    assert aggregate_board["decided_slots"] == 3 and aggregate_board["ties"] == 0
    assert aggregate_board["verified"] == 0 and aggregate_board["sound"] is False
    assert len(aggregate_board["unverifiable"]) == 3
    assert all(aggregate_entry.startswith("no_fixture:")
               for aggregate_entry in aggregate_board["unverifiable"])


def test_champion_path_board_and_undecided_refusal(repo: Repository) -> None:
    from seasonline.errors import RefusalError
    from seasonline.playoff_summary import bracket_champion_path
    from tests.factories import refused

    _setup, bracket = complete_playoff(repo, name="Path Cup", winner_index=0)
    champion_board = bracket_champion_path(repo, int(bracket["id"]))
    assert champion_board["champion"] == "Alpha" and champion_board["wins"] == 2
    assert [step["round_name"] for step in champion_board["steps"]] == ["semi-final", "final"]
    assert champion_board["findings"] == []
    _setup2, open_bracket, _semis = seeded_playoff(repo, name="Open Path Cup")
    with refused("champion_undecided", RefusalError):
        bracket_champion_path(repo, int(open_bracket["id"]))


def test_season_cup_completion_board(repo: Repository) -> None:
    from seasonline.playoff_summary import season_cup_completion

    season_setup, _bracket = complete_playoff(repo, name="Season Cup", winner_index=0)
    season_board = season_cup_completion(
        repo, season_id=int(season_setup["season"]["id"]), as_of="2026-11-01")
    assert season_board["brackets"] == 1 and season_board["complete"] == 1
    assert season_board["all_complete"] is True and season_board["blockers"] == []
    assert season_board["cups"][0]["champion"] == "Alpha"
    assert season_board["cups"][0]["status"] == "complete"


def test_bracket_integrity_summary_combines_boards(
        repo: Repository) -> None:
    from seasonline.playoff_summary import bracket_integrity_summary

    integrity_setup, integrity_bracket, integrity_semis = seeded_playoff(
        repo, name="Integrity Cup")
    integrity_open = bracket_integrity_summary(repo, int(integrity_bracket["id"]))
    assert integrity_open["champion"] is None
    assert integrity_open["decided"] == 0
    slot_winner(repo, integrity_semis[0], integrity_setup["teams"][0])
    integrity_final = slot_winner(
        repo, integrity_semis[1], integrity_setup["teams"][1])["advanced_to"]
    slot_winner(repo, integrity_final, integrity_setup["teams"][0])
    integrity_done = bracket_integrity_summary(repo, int(integrity_bracket["id"]))
    assert integrity_done["champion"] == "Alpha"
    assert integrity_done["completion_basis_points"] == 10000
    assert integrity_done["sound"] is False  # no fixture scores stored
    assert integrity_done["findings"]


def test_bracket_board_summaries(repo: Repository) -> None:
    from seasonline.cup_summaries import (
        bracket_aggregate_summary,
        bracket_audit_summary,
        bracket_champion_summary,
        season_cup_summary,
    )

    board_setup, board_bracket, board_semis = seeded_playoff(
        repo, name="Board Cup")
    board_id = int(board_bracket["id"])
    audit_row = bracket_audit_summary(repo, board_id)
    assert audit_row["decided"] == 0 and audit_row["champion"] is None
    slot_winner(repo, board_semis[0], board_setup["teams"][0])
    board_final = slot_winner(
        repo, board_semis[1], board_setup["teams"][1])["advanced_to"]
    slot_winner(repo, board_final, board_setup["teams"][0])
    champion_row = bracket_champion_summary(repo, board_id)
    assert champion_row["champion"] == "Alpha"
    assert champion_row["wins"] == 2
    aggregate_row = bracket_aggregate_summary(repo, board_id)
    assert aggregate_row["decided_slots"] == 3
    season_row = season_cup_summary(
        repo, season_id=int(board_setup["season"]["id"]),
        as_of="2026-09-01")
    assert season_row["brackets"] >= 1


def test_bracket_soundness_summary(repo: Repository) -> None:
    from seasonline.cup_summaries import bracket_soundness_summary

    _soundness_setup, soundness_bracket, _soundness_semis = seeded_playoff(
        repo, name="Soundness Cup")
    soundness_row = bracket_soundness_summary(
        repo, int(soundness_bracket["id"]))
    assert soundness_row["name"] == "Soundness Cup"
    assert isinstance(soundness_row["sound"], bool)
    assert soundness_row["champion"] is None


def test_cup_ready_summary_row(repo: Repository) -> None:
    from seasonline.cup_summaries import cup_ready_summary

    ready_setup, _ready_bracket, _ready_semis = seeded_playoff(
        repo, name="Ready Cup")
    ready_row = cup_ready_summary(
        repo, season_id=int(ready_setup["season"]["id"]),
        as_of="2026-09-01")
    assert ready_row["all_complete"] is False
    assert ready_row["brackets"] >= 1
