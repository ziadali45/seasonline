"""Youth age-band pathways: birthday cutoffs and mid-season ageing out.

Pure functions over caller-supplied players.  A band is judged at an
explicit cutoff date -- the birthday a player has reached by then
decides the band, not the age they happen to be on matchday -- so a
player who turns too old in November was still correctly registered
in September, and the board names the exact last day they may play
instead of discovering it at a team-sheet check.  Every refusal is
typed; no date is ever clamped into the season to make it fit.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _path_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import age_on


class PathwayPlayer(NamedTuple):
    """One youth player asking which band the cutoff puts them in."""

    pathway_player_id: int
    pathway_name: str
    pathway_born: date


class PathwayLine(NamedTuple):
    """Band verdict for one player, with the exact eligible span."""

    line_player_id: int
    line_name: str
    line_born: date
    line_age_at_cutoff: int
    line_category: str
    line_eligible_from: date | None
    line_eligible_until: date | None
    line_ages_out_on: date
    line_next_band_max_age: int | None
    line_days_eligible: int


class PathwayBoard(NamedTuple):
    """Whole-squad pathway picture at one cutoff and season span."""

    board_lines: tuple[PathwayLine, ...]
    board_in_band: int
    board_ages_out_mid_season: int
    board_too_old: int
    board_too_young: int
    board_eligible_basis_points: int
    board_earliest_born: date
    board_latest_born: date


def turns_on(born: date, years: int) -> date:
    """Date a player turns ``years``; 29 Feb birthdays fall on 1 Mar
    in non-leap years, matching ``age_on`` exactly."""
    try:
        return date(born.year + years, born.month, born.day)
    except ValueError:
        return date(born.year + years, 3, 1)


def cutoff_birth_window(cutoff_on: date, *, min_age: int,
                        max_age: int) -> tuple[date, date]:
    """Earliest and latest birth dates inside the band at the cutoff.

    The latest-born eligible player turns ``min_age`` exactly on the
    cutoff; the earliest-born turns ``max_age + 1`` the day after it.
    Publishing the window lets a registrar answer a parent from two
    dates instead of re-deriving the arithmetic per child.
    """
    _path_bad(not 4 <= min_age <= 21, "pathway_min_age",
              "minimum band age must lie in 4..21")
    _path_bad(not min_age <= max_age <= 23, "pathway_max_age",
              "maximum band age must lie at or above the minimum, within 23")
    latest_born = _shift_years(cutoff_on, -min_age)
    earliest_born = _shift_years(cutoff_on, -(max_age + 1)) + timedelta(days=1)
    return earliest_born, latest_born


def _shift_years(day: date, years: int) -> date:
    """Same month/day ``years`` away; 29 Feb lands on 28 Feb."""
    try:
        return date(day.year + years, day.month, day.day)
    except ValueError:
        return date(day.year + years, 2, 28)


def _checked_players(players: Sequence[PathwayPlayer],
                     season_end: date) -> tuple[PathwayPlayer, ...]:
    """Players as supplied, refusing blanks, duplicates, future births."""
    _path_bad(not players, "pathway_players_empty",
              "at least one youth player is required")
    _path_bad(any(player.pathway_player_id < 1 for player in players),
              "pathway_player_id", "pathway player id must be positive")
    _path_bad(any(not player.pathway_name.strip() for player in players),
              "pathway_player_name", "pathway player name must be non-blank")
    _path_bad(any(player.pathway_born > season_end for player in players),
              "pathway_born_after_season",
              "a player born after the season ends has no pathway in it")
    player_ids = [player.pathway_player_id for player in players]
    _path_bad(len(set(player_ids)) != len(player_ids), "pathway_player_duplicate",
              "a player appears once on a pathway board")
    return tuple(players)


def pathway_board(players: Sequence[PathwayPlayer], *, cutoff_on: date,
                  season_start: date, season_end: date, min_age: int,
                  max_age: int, band_step: int = 2,
                  youth_ceiling_age: int = 18) -> PathwayBoard:
    """Judge every player against the band at the cutoff date.

    Categories partition the squad: ``in_band`` all season,
    ``ages_out_mid_season`` (eligible at the cutoff, too old before
    the season ends, with the exact last eligible day),
    ``too_old_at_cutoff`` and ``too_young_at_cutoff``.  A too-young
    player who turns ``min_age`` during the season still gets that
    eligible-from date, so a January birthday is a delayed start,
    not a rejection.  ``next_band_max_age`` steps by ``band_step``
    and is None once the next band would pass the youth ceiling --
    that player graduates to senior football, not another youth band.
    """
    _path_bad(season_end < season_start, "pathway_season_span",
              "season ends before it starts")
    _path_bad(cutoff_on > season_end, "pathway_cutoff_after_season",
              "band cutoff falls after the season it judges")
    _path_bad(not 1 <= band_step <= 4, "pathway_band_step",
              "band step must lie in 1..4 years")
    _path_bad(not max_age <= youth_ceiling_age <= 23, "pathway_youth_ceiling",
              "youth ceiling must lie at or above the band maximum, within 23")
    earliest_born, latest_born = cutoff_birth_window(
        cutoff_on, min_age=min_age, max_age=max_age)
    checked = _checked_players(players, season_end)
    lines: list[PathwayLine] = []
    for player in sorted(checked, key=lambda row: (row.pathway_born,
                                                   row.pathway_name)):
        born = player.pathway_born
        age_at_cutoff = age_on(born, cutoff_on) if born <= cutoff_on else -1
        ages_out_on = turns_on(born, max_age + 1)
        turns_min_on = turns_on(born, min_age)
        if age_at_cutoff > max_age:
            category = "too_old_at_cutoff"
        elif age_at_cutoff < min_age:
            category = "too_young_at_cutoff"
        elif ages_out_on <= season_end:
            category = "ages_out_mid_season"
        else:
            category = "in_band"
        span_from = max(season_start, turns_min_on)
        span_until = min(season_end, ages_out_on - timedelta(days=1))
        eligible_from: date | None = span_from if span_from <= span_until else None
        eligible_until: date | None = span_until if span_from <= span_until else None
        days_eligible = ((span_until - span_from).days + 1
                         if span_from <= span_until else 0)
        next_band = max_age + band_step
        lines.append(PathwayLine(
            line_player_id=player.pathway_player_id,
            line_name=player.pathway_name, line_born=born,
            line_age_at_cutoff=age_at_cutoff, line_category=category,
            line_eligible_from=eligible_from,
            line_eligible_until=eligible_until, line_ages_out_on=ages_out_on,
            line_next_band_max_age=(next_band if next_band <= youth_ceiling_age
                                    else None),
            line_days_eligible=days_eligible))
    counts = {name: sum(1 for line in lines if line.line_category == name)
              for name in ("in_band", "ages_out_mid_season",
                           "too_old_at_cutoff", "too_young_at_cutoff")}
    return PathwayBoard(
        board_lines=tuple(lines), board_in_band=counts["in_band"],
        board_ages_out_mid_season=counts["ages_out_mid_season"],
        board_too_old=counts["too_old_at_cutoff"],
        board_too_young=counts["too_young_at_cutoff"],
        board_eligible_basis_points=basis_points_of(
            counts["in_band"] + counts["ages_out_mid_season"], len(lines)),
        board_earliest_born=earliest_born, board_latest_born=latest_born)
