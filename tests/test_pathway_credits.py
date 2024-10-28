"""Homegrown pathway credit engine tests."""

import random

from seasonline.errors import InputError
from seasonline.pathway_credits import CreditEntry, homegrown_credit_board
from tests.factories import assert_refusals


def test_credit_board_exact_statuses_and_quota() -> None:
    board = homegrown_credit_board([
        CreditEntry(1, "Club Kid", 4, 4),
        CreditEntry(2, "Association Kid", 1, 3),
        CreditEntry(3, "Nearly", 2, 0),
        CreditEntry(4, "Import", 0, 1),
    ], required_years=3, quota_minimum=3)
    assert (board.credit_club_trained, board.credit_association_trained,
            board.credit_not_homegrown) == (1, 1, 2)
    assert board.credit_total_bp == 10000 + 10000 + 6666 + 3333
    assert (board.credit_shortfall, board.credit_verdict) == (1, "quota_short")
    by_name = {line.credit_line_name: line for line in board.credit_lines}
    assert by_name["Club Kid"].credit_line_status == "club_trained"
    assert by_name["Nearly"].credit_line_years_short == 1
    assert by_name["Import"].credit_line_credit_bp == 3333
    met = homegrown_credit_board(
        [CreditEntry(1, "Club Kid", 3, 0)], quota_minimum=1)
    assert (met.credit_shortfall, met.credit_verdict) == (0, "quota_met")


def test_credit_refusals() -> None:
    entry = CreditEntry(1, "Kid", 2, 2)
    credit_cases = (
        ("credit_entries_empty", lambda: homegrown_credit_board([])),
        ("credit_required_years", lambda: homegrown_credit_board(
            [entry], required_years=0)),
        ("credit_quota_minimum", lambda: homegrown_credit_board(
            [entry], quota_minimum=41)),
        ("credit_player_id", lambda: homegrown_credit_board(
            [entry._replace(credit_player_id=0)])),
        ("credit_player_name", lambda: homegrown_credit_board(
            [entry._replace(credit_name=" ")])),
        ("credit_years", lambda: homegrown_credit_board(
            [entry._replace(credit_club_years=13)])),
        ("credit_player_duplicate", lambda: homegrown_credit_board(
            [entry, entry])),
    )
    assert_refusals(credit_cases, InputError)


def test_credit_property_partition_and_caps() -> None:
    rng = random.Random(808001)
    for credit_trial in range(120):
        entries = [CreditEntry(index + 1, f"H{credit_trial}-{index}",
                               rng.randint(0, 8), rng.randint(0, 8))
                   for index in range(rng.randint(1, 20))]
        judged = homegrown_credit_board(entries, quota_minimum=5)
        assert (judged.credit_club_trained
                + judged.credit_association_trained
                + judged.credit_not_homegrown) == len(entries)
        assert judged.credit_total_bp <= 10000 * len(entries)
        assert (judged.credit_shortfall == 0) == (
            judged.credit_verdict == "quota_met")


def test_homegrown_and_callup_verbs_over_stored_rows(repo, setup) -> None:
    from seasonline.pathway_adapters import (
        team_homegrown_credits,
        team_reserve_callup,
    )
    from tests.factories import make_registered_player

    alpha = setup["teams"][0]
    make_registered_player(repo, "Local Lad", alpha)
    pathway_credits_season_id = int(setup["season"]["id"])
    credits = team_homegrown_credits(
        repo, int(alpha["id"]), season_id=pathway_credits_season_id, as_of="2026-09-01",
        required_years=1, quota_minimum=1)
    assert credits["club_trained"] == 1
    assert credits["verdict"] == "quota_met"
    callup = team_reserve_callup(
        repo, int(alpha["id"]), season_id=pathway_credits_season_id, as_of="2026-09-01")
    assert callup["within_cap"] == 1
    assert callup["players"][0]["remaining"] == 5
