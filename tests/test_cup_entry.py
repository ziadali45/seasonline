"""Exact tests for cup entry gates, seeding pots and draw pairing."""

from seasonline.cup_entry import CupEntrant, cup_entry_field
from tests.factories import assert_refusals


def _entrant(team: int, name: str, tier: int, position: int,
             players: int = 18, withdrawn: bool = False) -> CupEntrant:
    return CupEntrant(team, name, tier, position, players, withdrawn)


def test_entry_field_ranks_eligible_by_tier_then_position():
    field = cup_entry_field([
        _entrant(1, "Alpha", 1, 2), _entrant(2, "Beta", 1, 1),
        _entrant(3, "Gamma", 2, 1), _entrant(4, "Delta", 4, 1),
        _entrant(5, "Epsilon", 2, 3, players=9),
        _entrant(6, "Zeta", 3, 1, withdrawn=True)])
    assert [(line.entry_name, line.entry_seed_rank) for line in field.field_lines] == [
        ("Beta", 1), ("Alpha", 2), ("Gamma", 3),
        ("Epsilon", None), ("Zeta", None), ("Delta", None)]
    assert (field.field_eligible, field.field_refused) == (3, 3)
    assert field.field_eligible_basis_points == 5000
    assert field.field_tiers_present == (1, 2)
    blockers = {line.entry_name: line.entry_blockers for line in field.field_lines}
    assert blockers["Delta"] == ("tier_below_window:4>3",)
    assert blockers["Epsilon"] == ("squad_short:9/11",)
    assert blockers["Zeta"] == ("withdrawn",)


def test_entry_gates_accumulate_and_window_is_inclusive():
    field = cup_entry_field([_entrant(1, "Low", 5, 1, players=3, withdrawn=True),
                             _entrant(2, "Edge", 3, 8)],
                            min_tier=2, max_tier=3)
    low = next(line for line in field.field_lines if line.entry_name == "Low")
    assert low.entry_blockers == ("tier_below_window:5>3", "squad_short:3/11",
                                  "withdrawn")
    edge = next(line for line in field.field_lines if line.entry_name == "Edge")
    assert (edge.entry_eligible, edge.entry_seed_rank) == (True, 1)
    top = cup_entry_field([_entrant(3, "Top", 1, 1)], min_tier=2, max_tier=3)
    assert top.field_lines[0].entry_blockers == ("tier_above_window:1<2",)


def test_entry_refusals_are_typed():
    good = [_entrant(1, "Alpha", 1, 1)]
    assert_refusals([("cup_entrants_empty", lambda: cup_entry_field([])),
                     ("cup_min_tier", lambda: cup_entry_field(good, min_tier=0)),
                     ("cup_max_tier",
                      lambda: cup_entry_field(good, min_tier=3, max_tier=2)),
                     ("cup_min_squad",
                      lambda: cup_entry_field(good, min_registered_players=61)),
                     ("cup_entrant_duplicate",
                      lambda: cup_entry_field(good + good)),
                     ("cup_entrant_tier",
                      lambda: cup_entry_field([_entrant(1, "A", 21, 1)])),
                     ("cup_entrant_position",
                      lambda: cup_entry_field([_entrant(1, "A", 1, 0)])),
                     ("cup_entrant_name",
                      lambda: cup_entry_field([_entrant(1, " ", 1, 1)]))])


def _field_of(count: int):
    from seasonline.cup_entry import cup_entry_field as build_field

    return build_field([_entrant(index + 1, f"Team{index + 1:02d}", 1, index + 1)
                        for index in range(count)])


def test_seeding_pots_are_near_equal_larger_first():
    from seasonline.cup_entry import seeding_pots

    pots = seeding_pots(_field_of(10), pot_count=4)
    assert [(pot.pot_number, pot.pot_team_ids, pot.pot_best_rank,
             pot.pot_worst_rank) for pot in pots] == [
        (1, (1, 2, 3), 1, 3), (2, (4, 5, 6), 4, 6),
        (3, (7, 8), 7, 8), (4, (9, 10), 9, 10)]
    assert [pot.pot_names for pot in seeding_pots(_field_of(4), pot_count=4)] == [
        ("Team01",), ("Team02",), ("Team03",), ("Team04",)]
    assert_refusals([("cup_pot_count",
                      lambda: seeding_pots(_field_of(4), pot_count=0)),
                     ("cup_pots_above_field",
                      lambda: seeding_pots(_field_of(3), pot_count=4))])


def test_bye_allocation_top_seeds_rest_preliminary_plays():
    from seasonline.cup_entry import bye_allocation

    allocation = bye_allocation(_field_of(12))
    assert (allocation.bye_field_size, allocation.bye_bracket_size,
            allocation.bye_count) == (12, 16, 4)
    assert allocation.bye_team_ids == (1, 2, 3, 4)
    assert (allocation.bye_preliminary_ties,
            allocation.bye_preliminary_team_ids) == (4, (5, 6, 7, 8, 9, 10, 11, 12))
    exact = bye_allocation(_field_of(8))
    assert (exact.bye_count, exact.bye_preliminary_ties) == (0, 4)
    walkover = bye_allocation(_field_of(1))
    assert (walkover.bye_bracket_size, walkover.bye_count,
            walkover.bye_preliminary_ties) == (1, 0, 0)
    for size in range(2, 33):
        shaped = bye_allocation(_field_of(size))
        assert shaped.bye_count + 2 * shaped.bye_preliminary_ties == size
        assert shaped.bye_bracket_size >= size > shaped.bye_bracket_size // 2


def test_preliminary_draw_pairs_strongest_with_weakest():
    from seasonline.cup_entry import preliminary_draw

    ties = preliminary_draw(_field_of(12))
    assert [(tie.tie_home_rank, tie.tie_away_rank, tie.tie_rank_gap)
            for tie in ties] == [(5, 12, 7), (6, 11, 5), (7, 10, 3), (8, 9, 1)]
    assert ties[0].tie_home_name == "Team05"
    assert preliminary_draw(_field_of(1)) == ()
    assert [(tie.tie_home_rank, tie.tie_away_rank)
            for tie in preliminary_draw(_field_of(8))] == [
        (1, 8), (2, 7), (3, 6), (4, 5)]


def test_pot_group_draw_snakes_and_balances_rank_sums():
    from seasonline.cup_entry import pot_group_draw

    groups = pot_group_draw(_field_of(12), group_count=4)
    assert [group.group_team_ids for group in groups] == [
        (1, 8, 9), (2, 7, 10), (3, 6, 11), (4, 5, 12)]
    assert [group.group_rank_sum for group in groups] == [18, 19, 20, 21]
    assert groups[0].group_names == ("Team01", "Team08", "Team09")
    assert_refusals([("cup_group_count",
                      lambda: pot_group_draw(_field_of(12), group_count=1)),
                     ("cup_groups_remainder",
                      lambda: pot_group_draw(_field_of(10), group_count=4))])


def test_pot_group_draw_property_groups_partition_the_field():
    from seasonline.cup_entry import pot_group_draw

    for size, groups_count in ((8, 2), (12, 3), (12, 4), (16, 4), (20, 5)):
        groups = pot_group_draw(_field_of(size), group_count=groups_count)
        drawn = [team_id for group in groups for team_id in group.group_team_ids]
        assert sorted(drawn) == list(range(1, size + 1))
        sums = [group.group_rank_sum for group in groups]
        assert max(sums) - min(sums) <= groups_count
