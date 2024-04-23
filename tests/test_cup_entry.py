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
