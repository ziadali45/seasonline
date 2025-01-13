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
from seasonline.lazy_exports import make_lazy_getattr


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
    movement_ordered = _checked_table(table)
    _move_bad(promotion_places < 0, "movement_promotion_places",
              "promotion places must not be negative")
    _move_bad(relegation_places < 0, "movement_relegation_places",
              "relegation places must not be negative")
    _move_bad(playoff_places < 0, "movement_playoff_places",
              "playoff places must not be negative")
    _move_bad(playoff_places == 1, "movement_playoff_single",
              "a promotion playoff needs at least two slots")
    moving = promotion_places + playoff_places + relegation_places
    _move_bad(moving >= len(movement_ordered), "movement_places_cover_table",
              f"{moving} moving places cover all {len(movement_ordered)} teams")
    movement_lines: list[MovementLine] = []
    for movement_team in movement_ordered:
        position = movement_team.movement_position
        fate, movement_reason = "stays", "mid_table"
        if position <= promotion_places:
            fate, movement_reason = "promoted", f"top_{promotion_places}"
        elif position <= promotion_places + playoff_places:
            fate = "promotion_playoff"
            movement_reason = f"playoff_slot_{position - promotion_places}"
        elif position > len(movement_ordered) - relegation_places:
            fate, movement_reason = "relegated", f"bottom_{relegation_places}"
        movement_lines.append(MovementLine(fate_team_id=movement_team.movement_team_id,
                                  fate_name=movement_team.movement_name,
                                  fate_position=position, fate=fate,
                                  fate_reason=movement_reason))
    return MovementPlan(
        plan_lines=tuple(movement_lines),
        plan_promoted_ids=tuple(movement_line.fate_team_id for movement_line in movement_lines
                                if movement_line.fate == "promoted"),
        plan_playoff_ids=tuple(movement_line.fate_team_id for movement_line in movement_lines
                               if movement_line.fate == "promotion_playoff"),
        plan_relegated_ids=tuple(movement_line.fate_team_id for movement_line in movement_lines
                                 if movement_line.fate == "relegated"),
        plan_staying_ids=tuple(movement_line.fate_team_id for movement_line in movement_lines
                               if movement_line.fate == "stays"),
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
        fate, reprieve_reason = line.fate, line.fate_reason
        if line.fate_team_id in withdrawn:
            fate, reprieve_reason = "withdrawn", "withdrew"
        elif line.fate_team_id in reprieved:
            fate, reprieve_reason = "stays", "reprieved"
        elif line.fate_team_id in promoted and fate != "promoted":
            fate, reprieve_reason = "promoted", "promotion_passed_down"
        reprieve_lines.append(MovementLine(fate_team_id=line.fate_team_id,
                                  fate_name=line.fate_name,
                                  fate_position=line.fate_position,
                                  fate=fate, fate_reason=reprieve_reason))
    return ReprievePlan(
        reprieve_lines=tuple(reprieve_lines),
        reprieve_withdrawn_ids=tuple(team.movement_team_id for team in reprieve_ordered
                                     if team.movement_team_id in withdrawn),
        reprieve_reprieved_ids=tuple(reprieved),
        reprieve_promoted_ids=tuple(promoted),
        reprieve_relegated_ids=tuple(relegated),
        reprieve_vacancies=vacancies,
        reprieve_unfilled_vacancies=vacancies - len(reprieved))


_PREVIEW_NAMES = (
    "CompositionPreview", "PlayoffTie", "TierBalance",
    "composition_preview", "promotion_playoff_ties", "tier_balance",
)


__getattr__ = make_lazy_getattr("seasonline.movement_preview", _PREVIEW_NAMES, __name__)
