"""Promotion and relegation planning between divisions.

Pure functions over a finished (or current) league table.  Movement
is planned, never applied here: automatic places, the
playoff-for-promotion slots below them, reprieves when a side
withdraws, and the tier capacity balance the moves leave behind
are all judged as data first, so next season's composition can be
previewed and refused before any team row changes division.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _move_bad


class MovementTeam(NamedTuple):
    """One table line: position, points and withdrawal state."""

    movement_team_id: int
    movement_name: str
    movement_position: int
    movement_points: int
    movement_withdrawn: bool = False


class MovementLine(NamedTuple):
    """Planned fate for one team, with the reason it was chosen."""

    fate_team_id: int
    fate_name: str
    fate_position: int
    fate: str
    fate_reason: str


class MovementPlan(NamedTuple):
    """Whole-division movement picture at the planned places."""

    plan_lines: tuple[MovementLine, ...]
    plan_promoted_ids: tuple[int, ...]
    plan_playoff_ids: tuple[int, ...]
    plan_relegated_ids: tuple[int, ...]
    plan_staying_ids: tuple[int, ...]
    plan_complete: bool


def _checked_table(table: Sequence[MovementTeam]) -> tuple[MovementTeam, ...]:
    """Table in position order, refusing gaps and duplicates.

    Positions must run 1..n with no gap: a missing position means
    the table handed over is not the table that was played, and
    planning movement over it would promote the wrong sides.
    """
    _move_bad(not table, "movement_table_empty",
              "at least one team is required to plan movement")
    _move_bad(any(team.movement_team_id < 1 for team in table),
              "movement_team_id", "movement team id must be positive")
    _move_bad(any(not team.movement_name.strip() for team in table),
              "movement_team_name", "movement team name must be non-blank")
    _move_bad(any(team.movement_points < 0 for team in table),
              "movement_points", "movement points must not be negative")
    positions = sorted(team.movement_position for team in table)
    _move_bad(positions != list(range(1, len(table) + 1)),
              "movement_positions", "table positions must run 1..n without gaps")
    team_ids = [team.movement_team_id for team in table]
    _move_bad(len(set(team_ids)) != len(team_ids), "movement_team_duplicate",
              "a team appears once in a division table")
    return tuple(sorted(table, key=lambda team: team.movement_position))


def movement_plan(table: Sequence[MovementTeam], *, promotion_places: int,
                  relegation_places: int, playoff_places: int = 0,
                  complete: bool = True) -> MovementPlan:
    """Automatic, playoff and relegation fates for one division.

    The top ``promotion_places`` go up, the next ``playoff_places``
    contest the final promotion slot, and the bottom
    ``relegation_places`` go down; everyone between stays.  Places
    must leave at least one staying side -- a division where every
    team moves is a restructuring, not promotion and relegation,
    and refuses rather than planning it under the wrong name.
    Withdrawn sides are still placed by position here; reprieve
    logic decides separately who benefits from a withdrawal.
    ``complete`` rides along so a mid-season preview can never be
    mistaken for the final movement.
    """
    ordered = _checked_table(table)
    _move_bad(promotion_places < 0, "movement_promotion_places",
              "promotion places must not be negative")
    _move_bad(relegation_places < 0, "movement_relegation_places",
              "relegation places must not be negative")
    _move_bad(playoff_places < 0, "movement_playoff_places",
              "playoff places must not be negative")
    _move_bad(playoff_places == 1, "movement_playoff_single",
              "a promotion playoff needs at least two slots")
    moving = promotion_places + playoff_places + relegation_places
    _move_bad(moving >= len(ordered), "movement_places_cover_table",
              f"{moving} moving places cover all {len(ordered)} teams")
    lines: list[MovementLine] = []
    for team in ordered:
        position = team.movement_position
        fate, reason = "stays", "mid_table"
        if position <= promotion_places:
            fate, reason = "promoted", f"top_{promotion_places}"
        elif position <= promotion_places + playoff_places:
            fate = "promotion_playoff"
            reason = f"playoff_slot_{position - promotion_places}"
        elif position > len(ordered) - relegation_places:
            fate, reason = "relegated", f"bottom_{relegation_places}"
        lines.append(MovementLine(fate_team_id=team.movement_team_id,
                                  fate_name=team.movement_name,
                                  fate_position=position, fate=fate,
                                  fate_reason=reason))
    return MovementPlan(
        plan_lines=tuple(lines),
        plan_promoted_ids=tuple(line.fate_team_id for line in lines
                                if line.fate == "promoted"),
        plan_playoff_ids=tuple(line.fate_team_id for line in lines
                               if line.fate == "promotion_playoff"),
        plan_relegated_ids=tuple(line.fate_team_id for line in lines
                                 if line.fate == "relegated"),
        plan_staying_ids=tuple(line.fate_team_id for line in lines
                               if line.fate == "stays"),
        plan_complete=complete)


class ReprievePlan(NamedTuple):
    """Movement after withdrawals: who leaves, who is reprieved."""

    reprieve_lines: tuple[MovementLine, ...]
    reprieve_withdrawn_ids: tuple[int, ...]
    reprieve_reprieved_ids: tuple[int, ...]
    reprieve_promoted_ids: tuple[int, ...]
    reprieve_relegated_ids: tuple[int, ...]
    reprieve_vacancies: int
    reprieve_unfilled_vacancies: int


def reprieve_plan(table: Sequence[MovementTeam], *, promotion_places: int,
                  relegation_places: int,
                  playoff_places: int = 0) -> ReprievePlan:
    """Adjust a movement plan for sides that withdraw.

    A withdrawn side leaves whatever its position.  Each withdrawal
    from outside the relegation places opens a vacancy in the
    division, filled by reprieving the highest-placed relegated
    side that has not itself withdrawn, in table order.  A
    withdrawn promoted side passes its promotion to the best
    remaining side below the promotion places that is neither
    withdrawn nor reprieved-into-staying by position alone -- the
    playoff slots are the queue, then the stayers.  Vacancies no
    relegated side can fill stay unfilled and are counted, never
    papered over by inventing a team.
    """
    base = movement_plan(table, promotion_places=promotion_places,
                         relegation_places=relegation_places,
                         playoff_places=playoff_places)
    reprieve_ordered = _checked_table(table)
    withdrawn = {team.movement_team_id for team in reprieve_ordered
                 if team.movement_withdrawn}
    fate_of = {line.fate_team_id: line.fate for line in base.plan_lines}
    vacancies = sum(1 for team_id in withdrawn
                    if fate_of[team_id] != "relegated")
    reprieved: list[int] = []
    for team_id in base.plan_relegated_ids:
        if len(reprieved) >= vacancies:
            break  # every vacancy filled; lower relegated sides still go
        if team_id not in withdrawn:
            reprieved.append(team_id)
    promoted = [team_id for team_id in base.plan_promoted_ids
                if team_id not in withdrawn]  # withdrawn champions pass it down
    promotion_queue = [team_id for team_id in
                       base.plan_playoff_ids + base.plan_staying_ids
                       if team_id not in withdrawn]
    while len(promoted) < promotion_places and promotion_queue:
        promoted.append(promotion_queue.pop(0))
    relegated = [team_id for team_id in base.plan_relegated_ids
                 if team_id not in withdrawn and team_id not in reprieved]
    reprieve_lines: list[MovementLine] = []
    for line in base.plan_lines:
        fate, reason = line.fate, line.fate_reason
        if line.fate_team_id in withdrawn:
            fate, reason = "withdrawn", "withdrew"
        elif line.fate_team_id in reprieved:
            fate, reason = "stays", "reprieved"
        elif line.fate_team_id in promoted and fate != "promoted":
            fate, reason = "promoted", "promotion_passed_down"
        reprieve_lines.append(MovementLine(fate_team_id=line.fate_team_id,
                                  fate_name=line.fate_name,
                                  fate_position=line.fate_position,
                                  fate=fate, fate_reason=reason))
    return ReprievePlan(
        reprieve_lines=tuple(reprieve_lines),
        reprieve_withdrawn_ids=tuple(team.movement_team_id for team in reprieve_ordered
                                     if team.movement_team_id in withdrawn),
        reprieve_reprieved_ids=tuple(reprieved),
        reprieve_promoted_ids=tuple(promoted),
        reprieve_relegated_ids=tuple(relegated),
        reprieve_vacancies=vacancies,
        reprieve_unfilled_vacancies=vacancies - len(reprieved))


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
