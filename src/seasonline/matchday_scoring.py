"""Matchday scoring summary and team workload board.

Split from ``matchday_reporting``: the readiness board stays there,
while the scoring summary (goals, clean sheets, margins over one
matchday) and the per-team workload reading (fixture density and
rest around an explicit date) live here.  Pure assessors judge
plain facts first, then repository adapters gather stored rows;
``matchday_reporting`` re-exports these names for its callers.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _scoring_dataclass
from datetime import timedelta
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict


class MatchdayResultFacts(NamedTuple):
    """One recorded result on the matchday scoring board."""

    scoring_fixture_id: int  # fixture the result belongs to
    home_score: int  # goals scored by the home team
    away_score: int  # goals scored by the away team
    attendance: int | None  # recorded crowd, if counted
    result_verified: bool  # result verified rather than merely recorded


@_scoring_dataclass(slots=True, frozen=True, eq=True)
class MatchdayScoring(BlockerVerdict):
    """Scoring summary for one matchday's recorded results."""

    matches_recorded: int  # results counted on the board
    home_wins: int  # matches won by the home team
    draws: int  # matches drawn
    away_wins: int  # matches won by the away team
    home_goals: int  # goals scored by home teams
    away_goals: int  # goals scored by away teams
    clean_sheets: int  # team clean sheets across the board
    biggest_margin: int  # largest winning margin in goals
    total_attendance: int  # summed recorded attendance
    attendance_counted: int  # results carrying an attendance figure
    goals_per_match_basis_points: int  # goals per match, in basis points
    unverified_fixture_ids: tuple[int, ...]  # results awaiting verification


def assess_matchday_scoring(
        *, results: Iterable[MatchdayResultFacts]) -> MatchdayScoring:
    """Summarise one matchday's scoring from recorded results.

    Unverified results still count toward the scoring picture -- the
    goals were scored -- but they are named as blockers so the board
    is never read as final while verification is outstanding.
    Attendance averages only over results that counted a crowd.
    """
    scoring_rows = list(results)
    for scoring_row in scoring_rows:
        require_input(scoring_row.home_score >= 0, "scoring_home_score",
                      "home score must not be negative")
        require_input(scoring_row.away_score >= 0, "scoring_away_score",
                      "away score must not be negative")
        require_input(scoring_row.attendance is None
                      or scoring_row.attendance >= 0, "scoring_attendance",
                      "attendance must not be negative")
    unverified = tuple(row.scoring_fixture_id for row in scoring_rows
                       if not row.result_verified)
    total_goals = sum(row.home_score + row.away_score for row in scoring_rows)
    return MatchdayScoring(
        matches_recorded=len(scoring_rows),
        home_wins=sum(1 for row in scoring_rows
                      if row.home_score > row.away_score),
        draws=sum(1 for row in scoring_rows
                  if row.home_score == row.away_score),
        away_wins=sum(1 for row in scoring_rows
                      if row.away_score > row.home_score),
        home_goals=sum(row.home_score for row in scoring_rows),
        away_goals=sum(row.away_score for row in scoring_rows),
        clean_sheets=sum((row.away_score == 0) + (row.home_score == 0)
                         for row in scoring_rows),
        biggest_margin=max((abs(row.home_score - row.away_score)
                            for row in scoring_rows), default=0),
        total_attendance=sum(row.attendance or 0 for row in scoring_rows),
        attendance_counted=sum(1 for row in scoring_rows
                               if row.attendance is not None),
        goals_per_match_basis_points=basis_points_of(
            total_goals, len(scoring_rows)),
        unverified_fixture_ids=unverified,
        blockers=tuple(f"result_unverified:{fixture_id}"
                       for fixture_id in unverified))


def matchday_scoring(repo: Repository, *, on: str,
                     division_id: int | None = None) -> dict[str, object]:
    """Scoring board for results recorded on fixtures played ``on``.

    Void results leave the board; disputed results count but read as
    unverified, matching the pure assessor's blocker rule.
    """
    scoring_day = parse_date(on, field="on")  # explicit scoring date
    if division_id is not None:  # scoring scoped to one division
        repo.get("division", division_id)  # refuse unknown scoring division
    result_rows = repo.store.query(
        "SELECT r.fixture_id, r.home_score, r.away_score, r.attendance,"
        " r.status AS result_status FROM results r"
        " JOIN fixtures f ON f.id = r.fixture_id"  # fixture date scope
        " WHERE f.scheduled_on = ? AND r.status != 'void'"
        " AND (? IS NULL OR f.division_id = ?) ORDER BY f.kickoff_at, f.id",
        (scoring_day.isoformat(), division_id, division_id))
    scoring = assess_matchday_scoring(results=[
        MatchdayResultFacts(
            scoring_fixture_id=int(row["fixture_id"]),
            home_score=int(row["home_score"]),
            away_score=int(row["away_score"]),
            attendance=(int(row["attendance"])
                        if row["attendance"] is not None else None),
            result_verified=str(row["result_status"]) == "verified")
        for row in result_rows])
    scoring_board: dict[str, object] = {
        "on": scoring_day.isoformat(), "division_id": division_id,
        "matches_recorded": scoring.matches_recorded,
        "home_wins": scoring.home_wins, "draws": scoring.draws,
        "away_wins": scoring.away_wins, "home_goals": scoring.home_goals,
        "away_goals": scoring.away_goals,
        "clean_sheets": scoring.clean_sheets,
        "biggest_margin": scoring.biggest_margin,
        "total_attendance": scoring.total_attendance,
        "attendance_counted": scoring.attendance_counted,
        "average_attendance": (scoring.total_attendance
                               // scoring.attendance_counted
                               if scoring.attendance_counted else None),
        "goals_per_match_basis_points": scoring.goals_per_match_basis_points,
        "unverified_fixture_ids": list(scoring.unverified_fixture_ids),
        "blockers": list(scoring.blockers),  # unverified result blockers
    }
    return scoring_board


@_scoring_dataclass(slots=True, frozen=True, eq=False)
class TeamWorkload(BlockerVerdict):
    """Fixture congestion for one team around the reading date."""

    fixtures_in_window: int  # fixtures inside the workload window
    shortest_rest_days: int | None  # shortest gap between fixtures
    congested_pairs: int  # fixture pairs inside the rest minimum
    next_fixture_on: str | None  # next fixture date at or after as_of


def assess_team_workload(*, as_of: str, fixture_dates: Iterable[str],
                         window_days: int = 14,
                         min_rest_days: int = 3) -> TeamWorkload:
    """Judge a team's fixture congestion from ``as_of``.

    Fixtures inside ``window_days`` count toward workload; any pair
    of consecutive fixtures closer than ``min_rest_days`` is a
    congestion blocker, because rest rules will bite somewhere.
    """
    require_input(window_days >= 1, "workload_window",
                  "workload window must be at least one day")
    require_input(min_rest_days >= 0, "workload_rest",
                  "minimum rest days must not be negative")
    reading_day = parse_date(as_of, field="as_of")
    ordered_dates = sorted(parse_date(value, field="scheduled_on")
                           for value in fixture_dates)
    in_window = [day for day in ordered_dates
                 if reading_day <= day
                 < reading_day + timedelta(days=window_days)]
    gaps = [(later - earlier).days
            for earlier, later in pairwise(ordered_dates)]
    congested = sum(1 for gap in gaps if gap < min_rest_days)
    future_dates = [day for day in ordered_dates if day >= reading_day]
    return TeamWorkload(
        fixtures_in_window=len(in_window),
        shortest_rest_days=min(gaps) if gaps else None,
        congested_pairs=congested,
        next_fixture_on=(future_dates[0].isoformat()
                         if future_dates else None),
        blockers=(("team_fixture_congestion",) if congested else ()))


def team_workload(repo: Repository, team_id: int, *, as_of: str,
                  window_days: int = 14) -> dict[str, object]:
    """Workload board for one team at ``as_of`` from stored fixtures."""
    workload_team = repo.get("team", team_id)
    division_row = repo.get("division", int(workload_team["division_id"]))
    fixture_date_rows = repo.store.query(
        "SELECT scheduled_on FROM fixtures"
        " WHERE (home_team_id = ? OR away_team_id = ?)"
        " AND status IN ('scheduled','confirmed','postponed')"
        " ORDER BY scheduled_on, id", (team_id, team_id))
    workload_assessment = assess_team_workload(
        as_of=as_of, window_days=window_days,
        min_rest_days=int(division_row["rest_days"] or 0),
        fixture_dates=[str(row["scheduled_on"]) for row in fixture_date_rows])
    workload_board: dict[str, object] = {
        "team_id": team_id, "team": workload_team["name"], "as_of": as_of,
        "window_days": window_days,  # workload window read
        "fixtures_in_window": workload_assessment.fixtures_in_window,
        "shortest_rest_days": workload_assessment.shortest_rest_days,
        "congested_pairs": workload_assessment.congested_pairs,
        "next_fixture_on": workload_assessment.next_fixture_on,
        "blockers": list(workload_assessment.blockers),  # congestion blocker
    }
    return workload_board
