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
from seasonline.repository import Repository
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


def team_squad_depth(repo: Repository, team_id: int, *, season_id: int,
                     as_of: str) -> dict[str, object]:
    """Position depth and window risk for one team's squad.

    Positions read from player rows, expiries from registrations,
    season dates from the season row -- the board joins the three
    facts a registration decision actually needs.  A team with no
    approved squad reports zero depth with every group thin,
    rather than refusing: the emptiness is the finding.
    """
    depth_team = repo.get("team", team_id)
    depth_season = repo.get("season", season_id)
    parse_date(as_of, field="as_of")
    depth_rows = repo.store.query(
        "SELECT p.position, r.eligible_until FROM registrations r"
        " JOIN players p ON p.id = r.player_id"
        " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'"
        " ORDER BY p.full_name, p.id", (team_id, season_id))
    depth_verdict = squad_position_depth(tuple(
        str(row["position"]) if row["position"] is not None else None
        for row in depth_rows))
    depth_window = registration_window_risk(tuple(
        str(row["eligible_until"]) if row["eligible_until"] is not None else None
        for row in depth_rows),
        registration_closes_on=str(depth_season["registration_closes_on"]),
        season_ends_on=str(depth_season["ends_on"]))
    return {"team_id": team_id, "team": depth_team["name"],
            "season_id": season_id, "season": depth_season["name"],
            "as_of": as_of, "squad": depth_verdict.depth_total,
            "counts": dict(depth_verdict.depth_counts),
            "thin_groups": list(depth_verdict.depth_thin_groups),
            "window": {
                "expiring_before_season_end":
                    depth_window.window_expiring_before_end,
                "expiring_before_registration_close":
                    depth_window.window_expiring_before_close,
                "share_before_end_basis_points":
                    depth_window.window_share_before_end_bp},
            "blockers": list(depth_verdict.depth_blockers)
            + list(depth_window.window_blockers)}


class AvailabilityDepth(NamedTuple):
    """Available cover after suspensions and clearance lapses."""

    availability_squad: int
    availability_available: int
    availability_suspended: int
    availability_no_clearance: int
    availability_share_bp: int
    availability_blockers: tuple[str, ...]


def availability_depth(*, squad: int, suspended: int, no_clearance: int,
                       min_available: int = 11) -> AvailabilityDepth:
    """Judge how much of a squad is actually available to play.

    Suspended and clearance-lapsed players may overlap; the
    caller counts each player once in ``suspended`` first, so
    available is squad minus both without double subtraction.
    Below ``min_available`` the team cannot field a side with
    cover, and the board blocks in exact player counts.
    """
    _depth_bad(min(squad, suspended, no_clearance) < 0,
               "availability_counts", "availability counts must not be negative")
    _depth_bad(suspended + no_clearance > squad,
               "availability_order",
               "unavailable players lie within the squad")
    _depth_bad(not 1 <= min_available <= 30, "availability_minimum",
               "minimum available must lie in 1..30")
    availability_available = squad - suspended - no_clearance
    return AvailabilityDepth(
        availability_squad=squad, availability_available=availability_available,
        availability_suspended=suspended,
        availability_no_clearance=no_clearance,
        availability_share_bp=basis_points_of(availability_available, squad),
        availability_blockers=tuple(blocker for blocker in (
            f"available_below_minimum:{availability_available}/{min_available}"
            if availability_available < min_available else "",
            f"suspended_players:{suspended}" if suspended else "",
            f"players_without_clearance:{no_clearance}"
            if no_clearance else "") if blocker))


class PathwayForecast(NamedTuple):
    """Homegrown pathway forecast: who qualifies next season."""

    pathway_qualifying_next: tuple[str, ...]
    pathway_two_years_short: int
    pathway_projected_homegrown: int
    pathway_blockers: tuple[str, ...]


def homegrown_pathway_forecast(
        histories: Sequence[tuple[str, int, int]], *,
        required_years: int = 3, quota_minimum: int = 8) -> PathwayForecast:
    """Forecast homegrown qualification one season ahead.

    Histories are (player, club years, association years).  A
    player one year short on either history qualifies next season
    if they stay registered; the projection counts current
    homegrown plus those, against the quota.  A projected
    shortfall blocks now, while recruitment can still fix it.
    """
    _depth_bad(not 1 <= required_years <= 8, "pathway_required_years",
               "required training years must lie in 1..8")
    _depth_bad(not 0 <= quota_minimum <= 40, "pathway_quota",
               "homegrown quota minimum must lie in 0..40")
    pathway_next: list[str] = []
    pathway_two_short = 0
    pathway_current = 0
    for pathway_name, pathway_club, pathway_assoc in histories:
        _depth_bad(not pathway_name.strip(), "pathway_player",
                   "pathway history must name a player")
        _depth_bad(not 0 <= pathway_club <= 12
                   or not 0 <= pathway_assoc <= 12,
                   "pathway_years", "training years must lie in 0..12")
        pathway_best = max(pathway_club, pathway_assoc)
        if pathway_best >= required_years:
            pathway_current += 1
        elif pathway_best == required_years - 1:
            pathway_next.append(pathway_name)
        elif pathway_best == required_years - 2:
            pathway_two_short += 1
    pathway_projected = pathway_current + len(pathway_next)
    pathway_shortfall = max(quota_minimum - pathway_projected, 0)
    return PathwayForecast(
        pathway_qualifying_next=tuple(sorted(pathway_next)),
        pathway_two_years_short=pathway_two_short,
        pathway_projected_homegrown=pathway_projected,
        pathway_blockers=((f"projected_homegrown_shortfall:{pathway_shortfall}",)
                          if pathway_shortfall else ()))


def registration_risk_summary(
        squads: Sequence[tuple[str, Sequence[str | None]]], *,
        registration_closes_on: str,
        season_ends_on: str) -> dict[str, object]:
    """One-row window-risk summary across named squads.

    Each squad is judged by the same window-risk engine; the
    summary totals expiries before close and before season end
    and names squads carrying either blocker, so a division
    board cannot hide one squad's run-in exposure in an average.
    """
    summary_rows = tuple(
        (squad_name, registration_window_risk(
            squad_expiries, registration_closes_on=registration_closes_on,
            season_ends_on=season_ends_on))
        for squad_name, squad_expiries in squads)
    summary_before_close = sum(row.window_expiring_before_close
                               for _name, row in summary_rows)
    summary_before_end = sum(row.window_expiring_before_end
                             for _name, row in summary_rows)
    summary_blocked = tuple(sorted(
        squad_name for squad_name, row in summary_rows
        if row.window_blockers))
    return {"registration_closes_on": registration_closes_on,
            "season_ends_on": season_ends_on,
            "squads": len(summary_rows),
            "expiring_before_close": summary_before_close,
            "expiring_before_end": summary_before_end,
            "blocked_squads": list(summary_blocked),
            "blockers": [f"squad_window_risk:{name}"
                         for name in summary_blocked]}


def availability_summary(*, squad: int, suspended: int,
                         no_clearance: int,
                         min_available: int = 11) -> dict[str, object]:
    """One-row availability verdict for boards and reports."""
    availability_verdict = availability_depth(
        squad=squad, suspended=suspended, no_clearance=no_clearance,
        min_available=min_available)
    return {"squad": availability_verdict.availability_squad,
            "available": availability_verdict.availability_available,
            "suspended": availability_verdict.availability_suspended,
            "no_clearance": availability_verdict.availability_no_clearance,
            "available_share_basis_points":
                availability_verdict.availability_share_bp,
            "blockers": list(availability_verdict.availability_blockers)}


def pathway_summary(histories: Sequence[tuple[str, int, int]], *,
                    required_years: int = 3,
                    quota_minimum: int = 8) -> dict[str, object]:
    """One-row homegrown pathway forecast for boards."""
    pathway_verdict = homegrown_pathway_forecast(
        histories, required_years=required_years,
        quota_minimum=quota_minimum)
    return {"qualifying_next_season":
                list(pathway_verdict.pathway_qualifying_next),
            "two_years_short": pathway_verdict.pathway_two_years_short,
            "projected_homegrown":
                pathway_verdict.pathway_projected_homegrown,
            "quota_minimum": quota_minimum,
            "blockers": list(pathway_verdict.pathway_blockers)}


def position_depth_summary(
        positions: Sequence[str | None], *,
        minimums: dict[str, int] | None = None) -> dict[str, object]:
    """One-row squad position depth verdict for boards."""
    depth_verdict = squad_position_depth(positions, minimums=minimums)
    return {"players": depth_verdict.depth_total,
            "counts": dict(depth_verdict.depth_counts),
            "thin_groups": list(depth_verdict.depth_thin_groups),
            "blockers": list(depth_verdict.depth_blockers)}
