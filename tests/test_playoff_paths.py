"""Exact-value tests for seeding, bracket paths and group qualification."""

from collections.abc import Callable

import pytest

from seasonline.errors import InputError
from seasonline.playoff_paths import (
    GroupEntry,
    Qualifier,
    Slot,
    bracket_progression,
    group_qualification,
    next_round_pairings,
    placement_pairings,
    seeding_fairness_audit,
)
from tests.factories import refused

SURVIVORS = [("Wolves", 8), ("Xenial", 1), ("York", 5), ("Zephyr", 3)]
GROUPS = {
    "A": [GroupEntry("A1", 7, 5, 9, 2), GroupEntry("A2", 4, 0, 4, 1),
          GroupEntry("A3", 4, 0, 4, 5), GroupEntry("A4", 1, -5, 1, 0)],
    "B": [GroupEntry("B1", 9, 6, 8, 0), GroupEntry("B2", 5, 1, 5, 3),
          GroupEntry("B3", 2, -2, 2, 1), GroupEntry("B4", 0, -5, 0, 9)],
    "C": [GroupEntry("C1", 6, 3, 6, 4), GroupEntry("C2", 4, 2, 3, 0),
          GroupEntry("C3", 4, 1, 7, 0), GroupEntry("C4", 3, -6, 2, 2)]}


def test_seeding_fairness_balanced_draw() -> None:
    audit = seeding_fairness_audit([("A", 1, "H", 8), ("D", 4, "E", 5),
                                    ("B", 2, "G", 7), ("C", 3, "F", 6)])
    assert audit.pairing_sums == (9, 9, 9, 9)
    assert (audit.expected_sum, audit.max_deviation, audit.total_deviation) == (9, 0, 0)
    assert (audit.balanced, audit.widest_seed_gap) == (True, 7)


def test_seeding_fairness_unbalanced_draw() -> None:
    audit = seeding_fairness_audit([("A", 1, "B", 2), ("C", 3, "D", 4)])
    assert audit.pairing_sums == (3, 7)
    assert (audit.expected_sum, audit.max_deviation, audit.total_deviation) == (5, 2, 4)
    assert (audit.balanced, audit.widest_seed_gap) == (False, 1)


def test_reseeding_pairs_best_with_worst_after_upsets() -> None:
    assert next_round_pairings(SURVIVORS, mode="reseed") == (("Xenial", "Wolves"),
                                                            ("Zephyr", "York"))


def test_fixed_bracket_pairs_neighbours_in_draw_order() -> None:
    assert next_round_pairings(SURVIVORS, mode="fixed") == (("Wolves", "Xenial"),
                                                           ("York", "Zephyr"))


def test_bracket_progression_mid_tournament() -> None:
    slots = [Slot("qf1", "quarter", "A", "H", "A"), Slot("qf2", "quarter", "D", "E", "E"),
             Slot("sf1", "semi", "A", "E", None), Slot("sf2", "semi", "B", "C", "B"),
             Slot("f1", "final", "B", None, None)]
    state = bracket_progression(slots)
    assert state.alive == ("A", "B", "E")
    assert state.eliminated == ("C", "D", "H")
    assert state.final_reachable == ("B", "A", "E")
    assert (state.finalists, state.champion, state.champion_path) == (("B",), None, ())
    assert state.pending_slots == ("sf1", "f1")


def test_bracket_progression_champion_path_and_bye() -> None:
    slots = [Slot("sf1", "semi", "A", "E", "A"), Slot("sf2", "semi", "B", "C", "B"),
             Slot("f1", "final", "A", "B", "B")]
    finished = bracket_progression(slots)
    assert (finished.champion, finished.champion_path) == ("B", ("sf2", "f1"))
    assert (finished.alive, finished.final_reachable) == (("B",), ("B",))
    assert finished.pending_slots == ()
    bye = bracket_progression([Slot("qf1", "quarter", "Solo", None, "Solo")])
    assert (bye.alive, bye.eliminated, bye.finalists) == (("Solo",), (), ())


def test_placement_pairings_order_bands_and_seeds() -> None:
    entries = [("E", 5, "semi"), ("C", 3, "semi"), ("H", 8, "quarter"),
               ("F", 6, "quarter"), ("G", 7, "quarter"), ("D", 4, "quarter")]
    assert placement_pairings(entries) == (("3rd place", "C", "E", 3, 5),
                                           ("5th-8th", "D", "H", 4, 8),
                                           ("5th-8th", "F", "G", 6, 7))


def test_group_qualification_with_best_runners_up() -> None:
    # A2 edges A3 on disciplinary points (1 vs 5) with all else level;
    # C3 (goal difference +1) and A3 (0) take the runner-up places.
    qualified = group_qualification(GROUPS, top_per_group=2, best_runners_up=2)
    assert [q.qualifier_team for q in qualified] == ["A1", "A2", "B1", "B2",
                                                     "C1", "C2", "C3", "A3"]
    assert qualified[-2] == Qualifier("C3", "C", 3, "best_runner_up", 4, 1)
    assert qualified[-1].route == "best_runner_up"
    assert all(q.route == "group" for q in qualified[:6])


def test_group_qualification_name_breaks_complete_tie() -> None:
    tied = {"X": [GroupEntry("Beta", 3, 1, 2, 0), GroupEntry("Alpha", 3, 1, 2, 0)]}
    only = group_qualification(tied, top_per_group=1, best_runners_up=0)
    assert [(q.qualifier_team, q.group_rank) for q in only] == [("Alpha", 1)]


def test_group_qualification_goals_for_before_discipline() -> None:
    group = {"Y": [GroupEntry("Low", 4, 0, 2, 0), GroupEntry("High", 4, 0, 6, 9)]}
    ranked = group_qualification(group, top_per_group=2, best_runners_up=0)
    assert [q.qualifier_team for q in ranked] == ["High", "Low"]


@pytest.mark.parametrize(("refusal_code", "invoke"), [
    ("audit_empty", lambda: seeding_fairness_audit([])),
    ("audit_teams", lambda: seeding_fairness_audit([("A", 1, "A", 2)])),
    ("audit_seed_set", lambda: seeding_fairness_audit([("A", 1, "B", 3), ("C", 4, "D", 5)])),
    ("pairing_mode", lambda: next_round_pairings(SURVIVORS, mode="random")),
    ("pairing_count", lambda: next_round_pairings([("A", 1), ("B", 2), ("C", 3)],
                                                  mode="reseed")),
    ("pairing_teams", lambda: next_round_pairings([("A", 1), ("A", 2)], mode="fixed")),
    ("pairing_seeds", lambda: next_round_pairings([("A", 1), ("B", 1)], mode="reseed")),
    ("bracket_empty", lambda: bracket_progression([])),
    ("bracket_slot_ids", lambda: bracket_progression(
        [Slot("q1", "quarter", "A", "B", None), Slot("q1", "quarter", "C", "D", None)])),
    ("bracket_finals", lambda: bracket_progression(
        [Slot("f1", "final", "A", "B", None), Slot("f2", "final", "C", "D", None)])),
    ("bracket_stage", lambda: bracket_progression([Slot("x1", "group", "A", "B", None)])),
    ("bracket_same_team", lambda: bracket_progression([Slot("q1", "quarter", "A", "A", None)])),
    ("bracket_winner", lambda: bracket_progression([Slot("q1", "quarter", "A", "B", "C")])),
    ("placement_empty", lambda: placement_pairings([])),
    ("placement_stage", lambda: placement_pairings([("A", 1, "final"), ("B", 2, "final")])),
    ("placement_cohort", lambda: placement_pairings(
        [("A", 1, "semi"), ("B", 2, "semi"), ("C", 3, "semi")])),
    ("placement_seeds", lambda: placement_pairings([("A", 1, "semi"), ("B", 1, "semi")])),
    ("placement_teams", lambda: placement_pairings([("A", 1, "semi"), ("A", 2, "semi")])),
    ("groups_empty", lambda: group_qualification({}, top_per_group=1, best_runners_up=0)),
    ("groups_top", lambda: group_qualification(GROUPS, top_per_group=0, best_runners_up=0)),
    ("groups_runners", lambda: group_qualification(GROUPS, top_per_group=2,
                                                    best_runners_up=4)),
    ("group_too_small", lambda: group_qualification(
        {"A": [GroupEntry("A1", 3, 1, 2, 0)]}, top_per_group=1, best_runners_up=1)),
    ("group_team_twice", lambda: group_qualification(
        {"A": [GroupEntry("Same", 3, 1, 2, 0)], "B": [GroupEntry("Same", 3, 1, 2, 0)]},
        top_per_group=1, best_runners_up=0)),
    ("group_row_negative", lambda: group_qualification(
        {"A": [GroupEntry("Neg", -1, 0, 0, 0)]}, top_per_group=1, best_runners_up=0)),
    ("team_blank", lambda: group_qualification(
        {"A": [GroupEntry(" ", 3, 1, 2, 0)]}, top_per_group=1, best_runners_up=0))])
def test_paths_refusal_codes(refusal_code: str, invoke: Callable[[], object]) -> None:
    with refused(refusal_code, InputError):
        invoke()
