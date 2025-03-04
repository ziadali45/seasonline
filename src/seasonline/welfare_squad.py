"""Squad-level welfare: rotation depth, youth load, return readiness.

Individual load boards say who is carrying the minutes; these
engines say whether the squad around them can absorb it -- how
widely starts are shared, whether youth players stay inside
their caps, and whether a player returning from suspension or
injury is actually cleared to play.  Pure functions over plain
facts the adapters read from registrations, sheets, suspensions
and medical clearances.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _squad_bad
from seasonline.money import basis_points_of


class RotationLine(NamedTuple):
    """Rotation depth and welfare risk for one team's squad."""

    rotation_team_id: int
    rotation_registered: int
    rotation_sheets: int
    rotation_distinct_starters: int
    rotation_ever_present: int
    rotation_unused_registered: int
    rotation_top_share_basis_points: int
    rotation_board_verdict: str


def rotation_lines(registered: Mapping[int, Sequence[int]],
                   sheets: Sequence[tuple[int, Sequence[int]]], *,
                   thin_starters: int = 13) -> tuple[RotationLine, ...]:
    """How widely each team shares starts across its squad.

    ``registered`` maps team to approved player ids and
    ``sheets`` carries (team, starter ids) per locked sheet.
    A team whose distinct starters do not exceed
    ``thin_starters`` is ``thin`` -- one injury forces an
    untested player in -- while ever-present starters beside a
    wide rotation read ``stretched`` and a shared load with
    nobody ever-present is ``deep``.  Starters who are not
    registered for the team refuse: the sheet and the register
    disagree, and depth built on that would mislead.
    """
    _squad_bad(not registered, "squad_registered_empty", "at least one team is required")
    _squad_bad(not 1 <= thin_starters <= 40, "squad_thin_bound",
               "thin rotation bound must lie in 1..40 starters")
    _squad_bad(any(team_id < 1 or not players or len(set(players)) != len(players)
                   for team_id, players in registered.items()), "squad_registered_bad",
               "registered squads must name each player once")
    rotation_sheets: dict[int, list[Sequence[int]]] = {team: [] for team in registered}
    for rotation_team, rotation_starters in sheets:
        _squad_bad(rotation_team not in registered, "squad_sheet_team_unknown",
                   "sheet team is not among the registered squads")
        _squad_bad(not rotation_starters
                   or len(set(rotation_starters)) != len(rotation_starters),
                   "squad_sheet_starters_bad", "sheet starters must be named once each")
        _squad_bad(any(player not in registered[rotation_team]
                       for player in rotation_starters), "squad_starter_unregistered",
                   "sheet starter is not registered for the team")
        rotation_sheets[rotation_team].append(rotation_starters)
    rotation_found: list[RotationLine] = []
    for rotation_team, rotation_players in registered.items():
        rotation_team_sheets = rotation_sheets[rotation_team]
        rotation_counts = {player: sum(1 for starters in rotation_team_sheets
                                       if player in starters)
                           for player in rotation_players}
        rotation_distinct = sum(1 for count in rotation_counts.values() if count)
        rotation_ever = sum(1 for count in rotation_counts.values()
                            if rotation_team_sheets and count == len(rotation_team_sheets))
        rotation_total_starts = sum(rotation_counts.values())
        rotation_verdict = ("no_sheets" if not rotation_team_sheets
                            else "thin" if rotation_distinct <= thin_starters
                            else "stretched" if rotation_ever else "deep")
        rotation_found.append(RotationLine(rotation_team_id=rotation_team,
            rotation_registered=len(rotation_players),
            rotation_sheets=len(rotation_team_sheets),
            rotation_distinct_starters=rotation_distinct,
            rotation_ever_present=rotation_ever,
            rotation_unused_registered=len(rotation_players) - rotation_distinct,
            rotation_top_share_basis_points=basis_points_of(
                max(rotation_counts.values(), default=0), rotation_total_starts),
            rotation_board_verdict=rotation_verdict))
    rotation_rank = {"thin": 0, "stretched": 1, "deep": 2, "no_sheets": 3}
    return tuple(sorted(rotation_found, key=lambda row: (rotation_rank[row.rotation_board_verdict],
                                                        row.rotation_team_id)))


class YouthLoadFact(NamedTuple):
    """One player's age and derived load for the youth audit."""

    youth_player_id: int
    youth_age_years: int
    youth_appearances: int
    youth_minutes: int


class YouthLoadLine(NamedTuple):
    """One youth player judged against appearance/minute caps."""

    youthcap_player_id: int
    youthcap_age_years: int
    youthcap_appearances: int
    youthcap_minutes: int
    youthcap_minutes_over: int
    youthcap_appearances_over: int
    youthcap_board_verdict: str


def youth_load_lines(facts: Sequence[YouthLoadFact], *, youth_age: int = 18,
                     max_minutes: int = 1800,
                     max_appearances: int = 30) -> tuple[YouthLoadLine, ...]:
    """Youth minutes cap audit over derived appearances.

    Players younger than ``youth_age`` are judged; adults are
    excluded from the board entirely rather than reported
    clear, so the board's length is the youth cohort.  A
    player over either cap is ``over_cap`` with the exact
    excess named, within ten percent of a cap is ``watch``,
    and the rest are ``clear``.  Rows sort worst excess first.
    """
    _squad_bad(not facts, "squad_youth_empty", "at least one player load fact is required")
    _squad_bad(not 5 <= youth_age <= 25, "squad_youth_age", "youth age must lie in 5..25")
    _squad_bad(not 1 <= max_minutes <= 20000, "squad_youth_minutes_cap",
               "youth minutes cap must lie in 1..20000")
    _squad_bad(not 1 <= max_appearances <= 200, "squad_youth_appearances_cap",
               "youth appearances cap must lie in 1..200")
    _squad_bad(any(fact.youth_player_id < 1 or not 4 <= fact.youth_age_years <= 80
                   or fact.youth_appearances < 0 or fact.youth_minutes < 0
                   for fact in facts), "squad_youth_fact_bad",
               "youth load facts must carry sane ages and counts")
    _squad_bad(len({fact.youth_player_id for fact in facts}) != len(facts),
               "squad_youth_duplicate", "youth load facts name each player once")
    youthcap_found: list[YouthLoadLine] = []
    for youthcap_fact in (fact for fact in facts if fact.youth_age_years < youth_age):
        youthcap_minutes_over = max(0, youthcap_fact.youth_minutes - max_minutes)
        youthcap_apps_over = max(0, youthcap_fact.youth_appearances - max_appearances)
        youthcap_watch = (youthcap_fact.youth_minutes * 10 >= max_minutes * 9
                          or youthcap_fact.youth_appearances * 10 >= max_appearances * 9)
        youthcap_verdict = ("over_cap" if youthcap_minutes_over or youthcap_apps_over
                            else "watch" if youthcap_watch else "clear")
        youthcap_found.append(YouthLoadLine(youthcap_player_id=youthcap_fact.youth_player_id,
            youthcap_age_years=youthcap_fact.youth_age_years,
            youthcap_appearances=youthcap_fact.youth_appearances,
            youthcap_minutes=youthcap_fact.youth_minutes,
            youthcap_minutes_over=youthcap_minutes_over,
            youthcap_appearances_over=youthcap_apps_over,
            youthcap_board_verdict=youthcap_verdict))
    _squad_bad(not youthcap_found, "squad_youth_none",
               "no youth players fall under the youth age")
    return tuple(sorted(youthcap_found, key=lambda row: (-row.youthcap_minutes_over,
                                                         -row.youthcap_appearances_over,
                                                         row.youthcap_player_id)))
