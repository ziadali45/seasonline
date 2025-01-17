"""Eligibility depth: registration windows and squad cover.

Census follow-through asks who is eligible; depth asks whether
enough of them are eligible in the right places at the right
time.  Registration window risk judges expiries against the
season's own dates, and position depth judges cover per position
group so a squad of twenty with one goalkeeper reads as thin
where it matters.  Pure functions over plain facts.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _depth_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date

POSITION_GROUPS = ("goalkeeper", "defender", "midfielder", "forward",
                   "unspecified")
_POSITION_ALIASES = {
    "gk": "goalkeeper", "goalkeeper": "goalkeeper", "keeper": "goalkeeper",
    "df": "defender", "defender": "defender", "centre-back": "defender",
    "full-back": "defender", "mf": "midfielder", "midfielder": "midfielder",
    "midfield": "midfielder", "fw": "forward", "forward": "forward",
    "striker": "forward", "winger": "forward",
}


def position_group(position: str | None) -> str:
    """Normalise a stored position into its cover group.

    Unknown or missing positions are ``unspecified``, never
    guessed into a group -- cover judged on invented positions
    would hide exactly the gap it exists to find.
    """
    if position is None:
        return "unspecified"
    return _POSITION_ALIASES.get(position.strip().lower(), "unspecified")


class PositionDepth(NamedTuple):
    """Cover per position group against minimums."""

    depth_counts: tuple[tuple[str, int], ...]
    depth_thin_groups: tuple[str, ...]
    depth_total: int
    depth_blockers: tuple[str, ...]


def squad_position_depth(positions: Sequence[str | None], *,
                         minimums: dict[str, int] | None = None,
                         ) -> PositionDepth:
    """Judge squad cover per position group.

    Default minimums are two goalkeepers and four of each
    outfield group -- a starting unit plus cover.  Unspecified
    players count toward the total but toward no group's cover.
    """
    depth_minimums = minimums or {"goalkeeper": 2, "defender": 4,
                                  "midfielder": 4, "forward": 4}
    for depth_group, depth_minimum in depth_minimums.items():
        _depth_bad(depth_group not in POSITION_GROUPS, "depth_group",
                   f"unknown position group {depth_group!r}")
        _depth_bad(not 0 <= depth_minimum <= 30, "depth_minimum",
                   "position minimum must lie in 0..30")
    depth_counts = dict.fromkeys(POSITION_GROUPS, 0)
    for depth_position in positions:
        depth_counts[position_group(depth_position)] += 1
    depth_thin = tuple(
        group for group in POSITION_GROUPS
        if group in depth_minimums
        and depth_counts[group] < depth_minimums[group])
    return PositionDepth(
        depth_counts=tuple((group, depth_counts[group])
                           for group in POSITION_GROUPS),
        depth_thin_groups=depth_thin, depth_total=len(positions),
        depth_blockers=tuple(
            f"thin_position_group:{group}:{depth_counts[group]}"
            f"/{depth_minimums[group]}" for group in depth_thin))


class WindowRisk(NamedTuple):
    """Registration expiry judged against the season window."""

    window_expiring_before_end: int
    window_expiring_before_close: int
    window_share_before_end_bp: int
    window_blockers: tuple[str, ...]


def registration_window_risk(expiries: Sequence[str | None], *,
                             registration_closes_on: str,
                             season_ends_on: str) -> WindowRisk:
    """Judge registration expiries against season dates.

    A registration expiring before the season ends leaves a
    player ineligible for the run-in; expiring before
    registration even closes is worse -- the player may never
    lawfully start.  Unrecorded expiries are not counted here;
    the expiry forecast already blocks on those by name.
    """
    window_close = parse_date(registration_closes_on,
                              field="registration_closes_on")
    window_end = parse_date(season_ends_on, field="season_ends_on")
    _depth_bad(window_end < window_close, "window_order",
               "season cannot end before registration closes")
    window_before_end = 0
    window_before_close = 0
    window_recorded = 0
    for window_expiry in expiries:
        if window_expiry is None:
            continue
        window_recorded += 1
        window_day = parse_date(window_expiry, field="eligible_until")
        if window_day < window_end:
            window_before_end += 1
        if window_day < window_close:
            window_before_close += 1
    return WindowRisk(
        window_expiring_before_end=window_before_end,
        window_expiring_before_close=window_before_close,
        window_share_before_end_bp=basis_points_of(window_before_end,
                                                   window_recorded),
        window_blockers=tuple(blocker for blocker in (
            f"expiring_before_season_end:{window_before_end}"
            if window_before_end else "",
            f"expiring_before_registration_close:{window_before_close}"
            if window_before_close else "") if blocker))
