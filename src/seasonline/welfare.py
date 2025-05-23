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
from itertools import pairwise
from typing import NamedTuple

from seasonline.board_shapes import verdict_count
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
                 "appearance role must be starter, substitute or unused")  # role set
    return tuple(sorted(appearances, key=lambda row: (row.appearance_player_id,
                                                      row.appearance_on)))


def load_lines(appearances: Sequence[AppearanceFact], *, as_of: date, window_days: int = 28,
               max_minutes: int = 450, max_appearances: int = 6) -> tuple[LoadLine, ...]:
    """Minutes and appearances per player over a rolling window.

    The window ends at ``as_of`` inclusive and starts ``window_days``
    earlier; appearances after ``as_of`` refuse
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
            load_starts=verdict_count(load_rows, "appearance_role", "starter"),
            load_substitute_appearances=sum(1 for row in load_rows
                                            if row.appearance_role == "substitute"),
            load_unused_bench=verdict_count(load_rows, "appearance_role", "unused"),
            load_minutes=load_minutes,
            load_competition_names=tuple(sorted({row.appearance_competition for row in load_rows})),
            load_minutes_share_basis_points=basis_points_of(
                load_minutes, sum(row.appearance_match_minutes for row in load_rows)),
            load_board_verdict=load_board_verdict))
    return tuple(sorted(load_found, key=lambda row: (-row.load_minutes, row.load_player_id)))


class PlayerCongestionLine(NamedTuple):
    """One player's busiest match span across competitions."""

    congested_player_id: int
    congested_matches: int
    congested_busiest_starts_on: date
    congested_busiest_minutes: int
    congested_competition_names: tuple[str, ...]
    congested_board_verdict: str


def congestion_lines(appearances: Sequence[AppearanceFact], *, window_days: int = 7,
                     max_matches: int = 3) -> tuple[PlayerCongestionLine, ...]:
    """Matches in ``window_days`` per player, bench namings excluded.

    Only played appearances congest a player; an unused bench naming is
    travel and preparation but not match load, and the load board already
    counts it separately.  The busiest inclusive span breaks ties to its
    earliest start, and its minutes ride along so three cameos read
    differently from three full matches at the same match count.
    """
    _welfare_bad(not 1 <= window_days <= 92, "welfare_congestion_window",
                 "congestion window must lie in 1..92 days")
    _welfare_bad(not 1 <= max_matches <= 31, "welfare_congestion_cap",
                 "congestion match cap must lie in 1..31")
    congested_by_player: dict[int, list[AppearanceFact]] = {}
    for congested_row in checked_appearances(appearances):
        if congested_row.appearance_role != "unused":
            congested_by_player.setdefault(congested_row.appearance_player_id,
                                           []).append(congested_row)
    _welfare_bad(not congested_by_player, "welfare_congestion_empty",
                 "no played appearances to judge for congestion")
    congested_found: list[PlayerCongestionLine] = []
    for congested_player, congested_rows in congested_by_player.items():
        congested_spans = []
        for congested_start in congested_rows:
            congested_inside = [row for row in congested_rows
                                if 0 <= (row.appearance_on
                                         - congested_start.appearance_on).days < window_days]
            congested_spans.append((len(congested_inside), -congested_start.appearance_on
                                    .toordinal(), congested_inside))
        congested_busiest = max(congested_spans, key=lambda span: (span[0], span[1]))[2]
        congested_names = tuple(sorted({row.appearance_competition
                                        for row in congested_busiest}))
        congested_verdict = ("congested" if len(congested_busiest) > max_matches
                             else "stretched" if len(congested_busiest) == max_matches
                             and len(congested_names) > 1 else "clear")
        congested_found.append(PlayerCongestionLine(congested_player_id=congested_player,
            congested_matches=len(congested_busiest),
            congested_busiest_starts_on=congested_busiest[0].appearance_on,
            congested_busiest_minutes=sum(row.appearance_minutes for row in congested_busiest),
            congested_competition_names=congested_names,
            congested_board_verdict=congested_verdict))
    return tuple(sorted(congested_found, key=lambda row: (-row.congested_matches,
                                                          -row.congested_busiest_minutes,
                                                          row.congested_player_id)))


class PlayerRestLine(NamedTuple):
    """Rest compliance for one player across competitions."""

    rest_player_id: int
    rest_matches: int
    rest_minimum_gap_days: int | None
    rest_breaches: int
    rest_cross_competition_breaches: int
    rest_worst_shortfall_days: int
    rest_board_verdict: str


def player_rest_lines(appearances: Sequence[AppearanceFact], *,
                      min_rest_days: int = 2) -> tuple[PlayerRestLine, ...]:
    """Gaps between played matches judged against the rest rule.

    A gap of ``min_rest_days`` or fewer between match dates breaches,
    matching the club rest board's reading, and a breach spanning two
    competitions is counted apart because neither scheduler owned the
    gap.  A player with one played match reports ``single`` rather than
    a fabricated clear.  Rows sort worst shortfall first, then player.
    """
    _welfare_bad(not 0 <= min_rest_days <= 14, "welfare_rest_minimum",
                 "player minimum rest must lie in 0..14 days")  # rest bound
    rest_by_player: dict[int, list[AppearanceFact]] = {}
    for rest_row in checked_appearances(appearances):
        if rest_row.appearance_role != "unused":
            rest_by_player.setdefault(rest_row.appearance_player_id, []).append(rest_row)
    _welfare_bad(not rest_by_player, "welfare_rest_empty",
                 "no played appearances to judge for rest")
    rest_found: list[PlayerRestLine] = []
    for rest_player, rest_rows in rest_by_player.items():
        rest_gaps = [(later.appearance_on - earlier.appearance_on).days
                     for earlier, later in pairwise(rest_rows)]
        rest_breach_rows = [(earlier, later) for earlier, later
                            in pairwise(rest_rows)
                            if (later.appearance_on - earlier.appearance_on).days
                            <= min_rest_days]
        rest_verdict = ("single" if not rest_gaps
                        else "breaching" if rest_breach_rows else "clear")
        rest_found.append(PlayerRestLine(rest_player_id=rest_player,
            rest_matches=len(rest_rows),
            rest_minimum_gap_days=min(rest_gaps) if rest_gaps else None,
            rest_breaches=len(rest_breach_rows),
            rest_cross_competition_breaches=sum(
                1 for earlier, later in rest_breach_rows
                if earlier.appearance_competition != later.appearance_competition),
            rest_worst_shortfall_days=max(
                (min_rest_days + 1 - gap for gap in rest_gaps if gap <= min_rest_days),
                default=0),
            rest_board_verdict=rest_verdict))
    return tuple(sorted(rest_found, key=lambda row: (-row.rest_worst_shortfall_days,
                                                     -row.rest_breaches, row.rest_player_id)))
