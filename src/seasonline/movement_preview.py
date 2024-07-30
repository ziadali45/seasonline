"""Next-season movement preview: tier balance, composition, playoff.

Split from ``movement_planning``: the fate plan and reprieves stay
there, while the forward-looking judgements -- whether a tier
stays within capacity, who composes next season's division, and
how the promotion playoff seeds -- live here.  Pure functions over
the plan ``movement_planning`` produced; ``movement_planning``
re-exports these names for its existing callers.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _move_bad
from seasonline.movement_planning import (
    MovementPlan,
    MovementTeam,
    _checked_table,
)


class TierBalance(NamedTuple):
    """Size arithmetic for one tier after planned movement."""

    balance_tier: int
    balance_current_size: int
    balance_arriving: int
    balance_departing: int
    balance_next_size: int
    balance_capacity: int
    balance_headroom: int
    balance_verdict: str


class CompositionPreview(NamedTuple):
    """Next-season membership for one division, names in order."""

    composition_staying_names: tuple[str, ...]
    composition_arriving_names: tuple[str, ...]
    composition_departing_names: tuple[str, ...]
    composition_next_names: tuple[str, ...]
    composition_next_size: int


def tier_balance(tier: int, *, current_size: int, arriving: int,
                 departing: int, capacity: int) -> TierBalance:
    """Judge whether planned movement keeps a tier within capacity.

    Arrivals are promotions from below plus relegations from
    above; departures are the mirror.  The verdict names the
    failure exactly -- ``over_capacity`` by the headroom shortfall,
    ``underfilled`` when the tier drops below half its capacity
    (a division too small to run a calendar), ``exact`` at
    capacity and ``within_capacity`` between -- because each asks
    for a different fix: extra relegations, reprieves, or nothing.
    """
    _move_bad(not 1 <= tier <= 20, "movement_balance_tier",
              "balance tier must lie in 1..20")
    _move_bad(current_size < 0, "movement_balance_current",
              "current tier size must not be negative")
    _move_bad(arriving < 0, "movement_balance_arriving",
              "arriving teams must not be negative")
    _move_bad(departing < 0, "movement_balance_departing",
              "departing teams must not be negative")
    _move_bad(capacity < 1, "movement_balance_capacity",
              "tier capacity must be at least one team")
    _move_bad(departing > current_size, "movement_balance_departures",
              f"{departing} departures from a tier of {current_size}")
    next_size = current_size + arriving - departing
    verdict = ("over_capacity" if next_size > capacity
               else "exact" if next_size == capacity
               else "underfilled" if next_size * 2 < capacity
               else "within_capacity")
    return TierBalance(balance_tier=tier, balance_current_size=current_size,
                       balance_arriving=arriving,
                       balance_departing=departing,
                       balance_next_size=next_size,
                       balance_capacity=capacity,
                       balance_headroom=capacity - next_size,
                       balance_verdict=verdict)


def composition_preview(plan: MovementPlan, *,
                        arriving_names: Sequence[str]) -> CompositionPreview:
    """Next-season division membership from a plan plus arrivals.

    Stayers keep table order; arrivals (promoted from below,
    relegated from above) follow in the order supplied, which the
    caller sorts by their own table.  Departing names are the
    promoted, playoff and relegated sides -- playoff sides leave
    the preview because their fate is not this division's to
    promise.  A name arriving that also stays refuses: the same
    club cannot be in the division twice.
    """
    _move_bad(any(not name.strip() for name in arriving_names),
              "movement_arriving_name", "arriving team name must be non-blank")
    _move_bad(len(set(arriving_names)) != len(arriving_names),
              "movement_arriving_duplicate", "an arriving team is listed twice")
    staying = tuple(line.fate_name for line in plan.plan_lines
                    if line.fate == "stays")
    _move_bad(bool(set(arriving_names) & set(staying)),
              "movement_arriving_stays",
              "an arriving team already stays in this division")
    departing = tuple(line.fate_name for line in plan.plan_lines
                      if line.fate != "stays")
    next_names = staying + tuple(arriving_names)
    return CompositionPreview(
        composition_staying_names=staying,
        composition_arriving_names=tuple(arriving_names),
        composition_departing_names=departing,
        composition_next_names=next_names,
        composition_next_size=len(next_names))


class PlayoffTie(NamedTuple):
    """One promotion-playoff semifinal pairing by table position."""

    playoff_tie_number: int
    playoff_home_team_id: int
    playoff_home_name: str
    playoff_home_position: int
    playoff_away_team_id: int
    playoff_away_name: str
    playoff_away_position: int
    playoff_second_leg_host_id: int


def promotion_playoff_ties(table: Sequence[MovementTeam], *,
                           promotion_places: int,
                           playoff_places: int) -> tuple[PlayoffTie, ...]:
    """Seed the promotion playoff: strongest slot meets weakest.

    With four slots below two automatic places the semifinals are
    third against sixth and fourth against fifth, the higher side
    hosting the second leg -- the reward for finishing higher that
    a two-legged playoff can actually pay.  Slot counts must be a
    power of two so every winner has a next round; anything else
    refuses instead of inventing a bye the charter never granted.
    Withdrawn sides in the slots refuse: their reprieve is planned
    by ``reprieve_plan`` before a draw is seeded over them.
    """
    _move_bad(playoff_places < 2 or bool(playoff_places & (playoff_places - 1)),
              "movement_playoff_shape",
              "playoff places must be a power of two, at least two")
    playoff_ordered = _checked_table(table)
    _move_bad(promotion_places < 0, "movement_playoff_promotion",
              "automatic promotion places must not be negative")
    slots = playoff_ordered[promotion_places:promotion_places + playoff_places]
    _move_bad(len(slots) != playoff_places, "movement_playoff_slots",
              "table does not carry every playoff slot")
    _move_bad(any(team.movement_withdrawn for team in slots),
              "movement_playoff_withdrawn",
              "a withdrawn side cannot be seeded into the playoff")
    ties: list[PlayoffTie] = []
    for tie_index in range(playoff_places // 2):
        higher = slots[tie_index]
        lower = slots[playoff_places - 1 - tie_index]
        ties.append(PlayoffTie(
            playoff_tie_number=tie_index + 1,
            playoff_home_team_id=lower.movement_team_id,
            playoff_home_name=lower.movement_name,
            playoff_home_position=lower.movement_position,
            playoff_away_team_id=higher.movement_team_id,
            playoff_away_name=higher.movement_name,
            playoff_away_position=higher.movement_position,
            playoff_second_leg_host_id=higher.movement_team_id))
    return tuple(ties)  # seeded semifinals
