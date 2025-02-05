"""Homegrown pathway credit engine tests."""

import random

from seasonline.errors import InputError
from seasonline.pathway_credits import CreditEntry, homegrown_credit_board
from tests.factories import assert_refusals


def test_credit_board_exact_statuses_and_quota() -> None:
    test_board = homegrown_credit_board([
        CreditEntry(1, "Club Kid", 4, 4),
        CreditEntry(2, "Association Kid", 1, 3),
        CreditEntry(3, "Nearly", 2, 0),
        CreditEntry(4, "Import", 0, 1),
    ], required_years=3, quota_minimum=3)
    assert (test_board.credit_club_trained, test_board.credit_association_trained,
            test_board.credit_not_homegrown) == (1, 1, 2)
    assert test_board.credit_total_bp == 10000 + 10000 + 6666 + 3333
    assert (test_board.credit_shortfall, test_board.credit_verdict) == (1, "quota_short")
    test_by_name = {line.credit_line_name: line for line in test_board.credit_lines}
    assert test_by_name["Club Kid"].credit_line_status == "club_trained"
    assert test_by_name["Nearly"].credit_line_years_short == 1
    assert test_by_name["Import"].credit_line_credit_bp == 3333
    test_met = homegrown_credit_board(
        [CreditEntry(1, "Club Kid", 3, 0)], quota_minimum=1)
    assert (test_met.credit_shortfall, test_met.credit_verdict) == (0, "quota_met")


def test_credit_refusals() -> None:
    test_entry = CreditEntry(1, "Kid", 2, 2)
    test_credit_cases = (
        ("credit_entries_empty", lambda: homegrown_credit_board([])),
        ("credit_required_years", lambda: homegrown_credit_board(
            [test_entry], required_years=0)),
        ("credit_quota_minimum", lambda: homegrown_credit_board(
            [test_entry], quota_minimum=41)),
        ("credit_player_id", lambda: homegrown_credit_board(
            [test_entry._replace(credit_player_id=0)])),
        ("credit_player_name", lambda: homegrown_credit_board(
            [test_entry._replace(credit_name=" ")])),
        ("credit_years", lambda: homegrown_credit_board(
            [test_entry._replace(credit_club_years=13)])),
        ("credit_player_duplicate", lambda: homegrown_credit_board(
            [test_entry, test_entry])),
    )
    assert_refusals(test_credit_cases, InputError)


def test_credit_property_partition_and_caps() -> None:
    test_rng = random.Random(808001)
    for test_credit_trial in range(120):
        test_entries = [CreditEntry(test_index + 1, f"H{test_credit_trial}-{test_index}",
                               test_rng.randint(0, 8), test_rng.randint(0, 8))
                   for test_index in range(test_rng.randint(1, 20))]
        test_judged = homegrown_credit_board(test_entries, quota_minimum=5)
        assert (test_judged.credit_club_trained
                + test_judged.credit_association_trained
                + test_judged.credit_not_homegrown) == len(test_entries)
        assert test_judged.credit_total_bp <= 10000 * len(test_entries)
        assert (test_judged.credit_shortfall == 0) == (
            test_judged.credit_verdict == "quota_met")


def test_homegrown_and_callup_verbs_over_stored_rows(repo, setup) -> None:
    from seasonline.pathway_adapters import (
        team_homegrown_credits,
        team_reserve_callup,
    )
    from tests.factories import make_registered_player

    test_alpha = setup["teams"][0]
    make_registered_player(repo, "Local Lad", test_alpha)
    test_pathway_credits_season_id = int(setup["season"]["id"])
    test_credits = team_homegrown_credits(
        repo, int(test_alpha["id"]), season_id=test_pathway_credits_season_id, as_of="2026-09-01",
        required_years=1, quota_minimum=1)
    assert test_credits["club_trained"] == 1
    assert test_credits["verdict"] == "quota_met"
    test_callup = team_reserve_callup(
        repo, int(test_alpha["id"]), season_id=test_pathway_credits_season_id, as_of="2026-09-01")
    assert test_callup["within_cap"] == 1
    assert test_callup["players"][0]["remaining"] == 5
