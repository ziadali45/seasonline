"""Player welfare and load management engines.

Minutes are not stored per player; they are derived from what
is stored -- locked team sheets naming starters and bench, the
division's match length, and substitution events with their
minutes.  A starter withdrawn at minute ``m`` is credited
``m`` minutes, a substitute entering at ``m`` the remainder of
the match, an unused substitute an appearance of zero minutes
that still counts as a bench naming.  Stoppage beyond the
match length credits no extra minutes.  Inconsistent namings
refuse typed rather than being repaired into a load figure.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _welfare_bad
from seasonline.money import basis_points_of


class NamingFact(NamedTuple):
    """One player named on one locked sheet, with change minutes."""

    naming_player_id: int
    naming_on: date
    naming_competition: str
    naming_role: str
    naming_match_minutes: int
    naming_sub_on_minute: int | None = None
    naming_sub_off_minute: int | None = None


class AppearanceFact(NamedTuple):
    """One derived appearance: role played and minutes credited."""

    appearance_player_id: int
    appearance_on: date
    appearance_competition: str
    appearance_role: str
    appearance_minutes: int
    appearance_match_minutes: int


def derive_appearances(namings: Sequence[NamingFact]) -> tuple[AppearanceFact, ...]:
    """Minutes per naming, refusing shapes the sheets cannot mean.

    A starter cannot also enter as a substitute and a bench
    player cannot be withdrawn before entering; either shape
    means the stored events disagree with the sheet, and a
    welfare board built on it would misstate load.  Change
    minutes must lie inside the match plus stoppage allowance.
    """
    _welfare_bad(not namings, "welfare_namings_empty", "at least one sheet naming is required")
    welfare_found: list[AppearanceFact] = []
    for welfare_row in namings:
        _welfare_bad(welfare_row.naming_player_id < 1, "welfare_player_id",
                     "naming player id must be positive")
        _welfare_bad(not welfare_row.naming_competition.strip(), "welfare_competition_blank",
                     "naming competition must be named")
        _welfare_bad(welfare_row.naming_role not in ("starter", "bench"), "welfare_role_bad",
                     "naming role must be starter or bench")
        _welfare_bad(not 10 <= welfare_row.naming_match_minutes <= 300,
                     "welfare_match_minutes", "match minutes must lie in 10..300")
        welfare_last = welfare_row.naming_match_minutes + 15
        for welfare_minute in (welfare_row.naming_sub_on_minute,
                               welfare_row.naming_sub_off_minute):
            _welfare_bad(welfare_minute is not None
                         and not 1 <= welfare_minute <= welfare_last,
                         "welfare_change_minute",
                         "substitution minute lies outside the match")
        _welfare_bad(welfare_row.naming_role == "starter"
                     and welfare_row.naming_sub_on_minute is not None,
                     "welfare_starter_enters", "a starter cannot enter as a substitute")
        _welfare_bad(welfare_row.naming_role == "bench" and welfare_row.naming_sub_on_minute is None
                     and welfare_row.naming_sub_off_minute is not None,
                     "welfare_bench_withdrawn", "an unused substitute cannot be withdrawn")
        _welfare_bad(welfare_row.naming_sub_on_minute is not None
                     and welfare_row.naming_sub_off_minute is not None
                     and welfare_row.naming_sub_off_minute <= welfare_row.naming_sub_on_minute,
                     "welfare_change_order", "a substitute is withdrawn after entering")
        welfare_found.append(_derived_appearance(welfare_row))
    return tuple(sorted(welfare_found, key=lambda row: (row.appearance_player_id,
                                                        row.appearance_on,
                                                        row.appearance_competition)))


def _derived_appearance(row: NamingFact) -> AppearanceFact:
    """Credited minutes and played role for one checked naming."""
    welfare_end = min(row.naming_sub_off_minute or row.naming_match_minutes,
                      row.naming_match_minutes)
    if row.naming_role == "starter":
        welfare_minutes, welfare_role = welfare_end, "starter"
    elif row.naming_sub_on_minute is None:
        welfare_minutes, welfare_role = 0, "unused"
    if row.naming_role == "bench" and row.naming_sub_on_minute is not None:
        welfare_minutes = max(0, welfare_end - row.naming_sub_on_minute)
        welfare_role = "substitute"
    return AppearanceFact(appearance_player_id=row.naming_player_id,
        appearance_on=row.naming_on, appearance_competition=row.naming_competition,
        appearance_role=welfare_role, appearance_minutes=welfare_minutes,
        appearance_match_minutes=row.naming_match_minutes)


class LoadLine(NamedTuple):
    """One player's load inside the rolling welfare window."""

    load_player_id: int
    load_appearances: int
    load_starts: int
    load_substitute_appearances: int
    load_unused_bench: int
    load_minutes: int
    load_competition_names: tuple[str, ...]
    load_minutes_share_basis_points: int
    load_board_verdict: str


def checked_appearances(appearances: Sequence[AppearanceFact]) -> tuple[AppearanceFact, ...]:
    """Appearances in player/date order, refusing impossible rows."""
    _welfare_bad(not appearances, "welfare_appearances_empty",
                 "at least one derived appearance is required")
    _welfare_bad(any(row.appearance_minutes < 0
                     or row.appearance_minutes > row.appearance_match_minutes
                     for row in appearances), "welfare_minutes_range",
                 "credited minutes lie inside the match length")
    _welfare_bad(any(row.appearance_role not in ("starter", "substitute", "unused")
                     for row in appearances), "welfare_appearance_role",
                 "appearance role must be starter, substitute or unused")
    return tuple(sorted(appearances, key=lambda row: (row.appearance_player_id,
                                                      row.appearance_on)))


def load_lines(appearances: Sequence[AppearanceFact], *, as_of: date, window_days: int = 28,
               max_minutes: int = 450, max_appearances: int = 6) -> tuple[LoadLine, ...]:
    """Minutes and appearances per player over a rolling window.

    The window ends at ``as_of`` inclusive and starts
    ``window_days`` earlier; appearances after ``as_of`` refuse
    rather than leaking future load into a welfare judgement.
    The minutes share is of the full-match minutes available in
    the window's namings, so a player named but unused reads
    lighter than one never named only through the bench count.
    ``overloaded`` beats either cap, ``at_cap`` meets one.
    """
    _welfare_bad(not 1 <= window_days <= 366, "welfare_load_window",
                 "load window must lie in 1..366 days")
    _welfare_bad(not 1 <= max_minutes <= 10000, "welfare_load_minutes_cap",
                 "load minutes cap must lie in 1..10000")
    _welfare_bad(not 1 <= max_appearances <= 100, "welfare_load_appearances_cap",
                 "load appearances cap must lie in 1..100")
    load_ordered = checked_appearances(appearances)
    _welfare_bad(any(row.appearance_on > as_of for row in load_ordered),
                 "welfare_appearance_future", "appearance lies after the load as-of date")
    load_from_ordinal = as_of.toordinal() - window_days + 1
    load_by_player: dict[int, list[AppearanceFact]] = {}
    for load_row in load_ordered:
        if load_row.appearance_on.toordinal() >= load_from_ordinal:
            load_by_player.setdefault(load_row.appearance_player_id, []).append(load_row)
    _welfare_bad(not load_by_player, "welfare_load_empty",
                 "no appearances fall inside the load window")
    load_found: list[LoadLine] = []
    for load_player, load_rows in load_by_player.items():
        load_minutes = sum(row.appearance_minutes for row in load_rows)
        load_played = sum(1 for row in load_rows if row.appearance_role != "unused")
        load_board_verdict = ("overloaded" if load_minutes > max_minutes
                        or load_played > max_appearances
                        else "at_cap" if load_minutes == max_minutes
                        or load_played == max_appearances else "clear")
        load_found.append(LoadLine(load_player_id=load_player, load_appearances=load_played,
            load_starts=sum(1 for row in load_rows if row.appearance_role == "starter"),
            load_substitute_appearances=sum(1 for row in load_rows
                                            if row.appearance_role == "substitute"),
            load_unused_bench=sum(1 for row in load_rows if row.appearance_role == "unused"),
            load_minutes=load_minutes,
            load_competition_names=tuple(sorted({row.appearance_competition for row in load_rows})),
            load_minutes_share_basis_points=basis_points_of(
                load_minutes, sum(row.appearance_match_minutes for row in load_rows)),
            load_board_verdict=load_board_verdict))
    return tuple(sorted(load_found, key=lambda row: (-row.load_minutes, row.load_player_id)))
