"""Homegrown quota compliance and squad age shape.

Split from the eligibility forecast: expiry and age transitions
project who stops being eligible, while this module judges the
squad a club has now -- homegrown counts against the quota minimum
per team, and the age profile nobody should plan around when the
squad is thin.  Pure functions over plain facts; the season adapter
reads stored registrations into them.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.board_shapes import board_lines, lower_median, season_board
from seasonline.errors import refuse_input_if as _forecast_bad
from seasonline.errors import refuse_range
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    REGISTRATION_TEAM_JOIN,
    SEASON_WHERE,
    TEAM_DIVISION_JOIN,
)


class HomegrownFact(NamedTuple):
    """One team's squad size and homegrown count for quota judging."""

    quota_team: str
    quota_squad: int
    quota_homegrown: int


class HomegrownLine(NamedTuple):
    """One team's quota position: shortfall and homegrown share."""

    line_team: str
    line_squad: int
    line_homegrown: int
    line_shortfall: int
    line_share_bp: int
    line_compliant: bool


class HomegrownBoard(NamedTuple):
    """League homegrown quota compliance, worst shortfall first."""

    quota_lines: tuple[HomegrownLine, ...]
    quota_minimum: int
    quota_compliant_teams: int
    quota_total_shortfall: int
    quota_blockers: tuple[str, ...]


def homegrown_quota_board(facts: Sequence[HomegrownFact], *,
                          quota_minimum: int = 8) -> HomegrownBoard:
    """Judge every team's homegrown count against the quota minimum.

    A team with a squad smaller than the minimum cannot comply by
    recruitment alone at current size, so its shortfall is still
    counted in full -- the board names what registration must fix,
    not what is convenient.  Homegrown above squad size refuses:
    the count cannot exceed the squad it is drawn from.
    """
    refuse_range(quota_minimum, 0, 40, 'quota_minimum', 'homegrown quota minimum')
    quota_lines: list[HomegrownLine] = []
    for quota_fact in facts:
        _forecast_bad(not quota_fact.quota_team.strip(), "quota_team",
                      "quota fact must name a team")
        _forecast_bad(quota_fact.quota_squad < 0, "quota_squad", "squad size must not be negative")
        _forecast_bad(not 0 <= quota_fact.quota_homegrown <= quota_fact.quota_squad,
                      "quota_homegrown", "homegrown count lies within the squad")
        quota_shortfall = max(quota_minimum - quota_fact.quota_homegrown, 0)
        quota_lines.append(HomegrownLine(
            line_team=quota_fact.quota_team, line_squad=quota_fact.quota_squad,
            line_homegrown=quota_fact.quota_homegrown, line_shortfall=quota_shortfall,
            line_share_bp=basis_points_of(quota_fact.quota_homegrown, quota_fact.quota_squad),
            line_compliant=quota_shortfall == 0))
    quota_lines.sort(key=lambda line: (-line.line_shortfall, line.line_team))
    quota_total_shortfall = sum(line.line_shortfall for line in quota_lines)
    return HomegrownBoard(quota_lines=tuple(quota_lines), quota_minimum=quota_minimum,
        quota_compliant_teams=sum(1 for line in quota_lines if line.line_compliant),
        quota_total_shortfall=quota_total_shortfall,
        quota_blockers=((f"homegrown_shortfall:{quota_total_shortfall}",)
                        if quota_total_shortfall else ()))


def season_homegrown_board(repo: Repository, *, season_id: int, as_of: str,
                           required_years: int = 3, quota_minimum: int = 8
                           ) -> dict[str, object]:
    """Homegrown quota compliance for every team in a season.

    Training years read from approved registration history exactly
    as the team credit board reads them: a season with a side of
    the same club is a club year, any approved season an
    association year, and either reaching ``required_years`` makes
    the player homegrown.  Teams with no approved squad still
    appear with a full shortfall -- an empty squad is the least
    compliant squad there is, not an exemption.
    """
    quota_season, _quota_day = repo.season_at(season_id, as_of)
    refuse_range(required_years, 1, 8, 'quota_required_years', 'required training years')
    quota_team_rows = repo.store.query(
        "SELECT t.id, t.name, t.club_name FROM teams t" + TEAM_DIVISION_JOIN
        + SEASON_WHERE +
        " ORDER BY t.name, t.id", (season_id,))
    quota_squad_rows = repo.store.query("SELECT r.team_id, r.player_id FROM registrations r"
        " WHERE r.season_id = ? AND r.status = 'approved'", (season_id,))
    quota_history_rows = repo.store.query(
        "SELECT r.player_id, r.season_id, t.club_name, t.name AS team_name"
        " FROM registrations r" + REGISTRATION_TEAM_JOIN
        + " WHERE r.status = 'approved' AND r.player_id IN ("
        " SELECT player_id FROM registrations WHERE season_id = ?"
        " AND status = 'approved')", (season_id,))
    quota_club_of_team = {int(str(row["id"])): str(row["club_name"] or row["name"])
                          for row in quota_team_rows}
    quota_squads: dict[int, list[int]] = {}
    for quota_row in quota_squad_rows:
        quota_squads.setdefault(int(str(quota_row["team_id"])), []).append(
            int(str(quota_row["player_id"])))
    quota_years: dict[tuple[int, str], set[int]] = {}
    quota_assoc_years: dict[int, set[int]] = {}
    for quota_history in quota_history_rows:
        quota_player = int(str(quota_history["player_id"]))
        quota_club = str(quota_history["club_name"] or quota_history["team_name"])
        quota_years.setdefault((quota_player, quota_club), set()).add(
            int(str(quota_history["season_id"])))
        quota_assoc_years.setdefault(quota_player, set()).add(int(str(quota_history["season_id"])))
    quota_facts = []
    for quota_team in quota_team_rows:
        quota_team_id = int(str(quota_team["id"]))
        quota_squad = quota_squads.get(quota_team_id, [])
        quota_homegrown = sum(1 for quota_player in quota_squad
            if len(quota_years.get((quota_player, quota_club_of_team[quota_team_id]), set()))
            >= required_years
            or len(quota_assoc_years.get(quota_player, set())) >= required_years)
        quota_facts.append(HomegrownFact(
            quota_team=str(quota_team["name"]), quota_squad=len(quota_squad),
            quota_homegrown=quota_homegrown))
    quota_verdict = homegrown_quota_board(tuple(quota_facts), quota_minimum=quota_minimum)
    return season_board(season_id, as_of, season=quota_season["name"],
        required_years=required_years, quota_minimum=quota_minimum,
        teams=len(quota_verdict.quota_lines), compliant_teams=quota_verdict.quota_compliant_teams,
        total_shortfall=quota_verdict.quota_total_shortfall,
        blockers=list(quota_verdict.quota_blockers),
        lines=board_lines(quota_verdict.quota_lines, ("team", "line_team"),
            ("squad", "line_squad"), ("homegrown", "line_homegrown"),
            ("shortfall", "line_shortfall"), ("share_basis_points", "line_share_bp"),
            ("compliant", "line_compliant")))


class SquadAgeProfile(NamedTuple):
    """Age shape of one squad: centre, spread and youth share."""

    profile_players: int
    profile_mean_age_bp: int
    profile_median_age: int | None
    profile_youth_share_bp: int
    profile_veteran_share_bp: int
    profile_age_span: int | None
    profile_blockers: tuple[str, ...]


def squad_age_profile(ages: Sequence[int], *, youth_max_age: int = 20, veteran_min_age: int = 30,
                      min_squad: int = 11) -> SquadAgeProfile:
    """Profile a squad's ages without hiding a thin squad.

    Mean age is basis points of a year (2450 means 24.50) so no
    float rounding enters the board; the median is the lower
    middle age for even squads, a real player's age rather than an
    invented half.  Youth and veteran shares are floored basis
    points.  A squad below ``min_squad`` blocks: its profile is
    still reported, but nobody should plan a season around it.
    """
    refuse_range(youth_max_age, 4, 30, 'profile_youth_age', 'youth maximum age')
    refuse_range(veteran_min_age, 18, 60, 'profile_veteran_age', 'veteran minimum age')
    _forecast_bad(youth_max_age >= veteran_min_age, "profile_age_order",
                  "youth maximum must sit below veteran minimum")
    refuse_range(min_squad, 1, 60, 'profile_min_squad', 'minimum squad')
    profile_ages = sorted(ages)
    for profile_age in profile_ages:
        refuse_range(profile_age, 4, 70, 'profile_age', 'player age')
    profile_count = len(profile_ages)
    return SquadAgeProfile(profile_players=profile_count,
        profile_mean_age_bp=(sum(profile_ages) * 100 // profile_count
                             if profile_count else 0),
        profile_median_age=lower_median(profile_ages),
        profile_youth_share_bp=basis_points_of(
            sum(1 for age in profile_ages if age <= youth_max_age), profile_count),
        profile_veteran_share_bp=basis_points_of(
            sum(1 for age in profile_ages if age >= veteran_min_age), profile_count),
        profile_age_span=(profile_ages[-1] - profile_ages[0] if profile_count else None),
        profile_blockers=((f"squad_below_minimum:{profile_count}/{min_squad}",)
                          if profile_count < min_squad else ()))


