"""Live congestion boards: weekly load, postponement risk, double-duty.

The pure engines in ``congestion_calendar`` and
``officials_double`` judge plain slots; this module reads stored
fixtures and appointments into those slots.  Clubs key on the
smallest team id they field, exactly as the congestion board
keys them, so all three boards name the same club the same way.
Nothing here writes.
"""

from __future__ import annotations

from typing import TypedDict

from seasonline.competition_adapters import _season_club_slots
from seasonline.congestion_calendar import (
    competition_mix_lines,
    congestion_risk_lines,
    congestion_streak_lines,
    congestion_summary,
    load_share_basis_points,
    postponement_candidates,
    rest_gap_lines,
    venue_clash_lines,
    weekly_load_board,
    weekly_load_summaries,
)
from seasonline.congestion_spans import (
    club_span_lines,
    competition_pair_lines,
    month_load_lines,
    weekday_load_lines,
)
from seasonline.cup_planning import CupFixtureSlot
from seasonline.errors import RefusalError
from seasonline.officials_double import (
    DutySlot,
    double_duty_lines,
    duty_summary,
    duty_week_lines,
    official_rest_lines,
    role_load_lines,
)
from seasonline.repository import Repository
from seasonline.timeutil import parse_date


class _LoadKwargs(TypedDict):
    """Shared weekly-load keyword shape, spelled once for its boards."""

    cup_competition: str
    playoff_competition: str
    max_per_week: int


def season_weekly_load(repo: Repository, season_id: int, *, as_of: str,
                       cup_competition: str = "Cup", playoff_competition: str = "Playoffs",
                       max_per_week: int = 3) -> dict[str, object]:
    """League/cup/playoff fixtures per club per calendar week.

    A season with no fixtures from ``as_of`` refuses rather than
    reporting an empty calendar as a clear one.
    """
    load_slots, load_names = _season_club_slots(repo, season_id, as_of=as_of)
    if not load_slots:
        raise RefusalError("weekly_load_no_fixtures",
                           f"season {season_id} has no fixtures from {as_of} for weekly load")
    load_kwargs: _LoadKwargs = {"cup_competition": cup_competition,
        "playoff_competition": playoff_competition, "max_per_week": max_per_week}
    load_board = weekly_load_board(load_slots, **load_kwargs)
    load_summaries = weekly_load_summaries(load_slots, **load_kwargs)
    return {"season_id": season_id, "as_of": as_of, "cup_competition": cup_competition,
            "playoff_competition": playoff_competition, "max_per_week": max_per_week,
            "club_weeks": len(load_board), "multi_competition_share_basis_points":
                load_share_basis_points(load_board), "overloaded_weeks": sum(1 for row in load_board
                                    if row.load_verdict == "overloaded"),
            "weeks": [{"club": load_names[row.load_team_id],
                       "week_start": row.load_week_start.isoformat(),
                       "league": row.load_league, "cup": row.load_cup,
                       "playoff": row.load_playoff, "total": row.load_total,
                       "competitions": list(row.load_competitions),
                       "verdict": row.load_verdict} for row in load_board],
            "clubs": [{"club": load_names[row.weekly_team_id], "weeks": row.weekly_weeks,
                       "league": row.weekly_league, "cup": row.weekly_cup,
                       "playoff": row.weekly_playoff,
                       "busiest_week": row.weekly_busiest_week.isoformat(),
                       "busiest_total": row.weekly_busiest_total,
                       "overloaded_weeks": row.weekly_overloaded_weeks, "multi_competition_weeks":
                           row.weekly_multi_competition_weeks, "verdict": row.weekly_verdict}
                      for row in load_summaries],
            "streaks": [{"club": load_names[row.streak_team_id], "longest_loaded_weeks":
                             row.streak_longest_loaded_weeks, "streak_starts_on": (
                             row.streak_starts_on.isoformat()
                             if row.streak_starts_on else None),
                         "loaded_weeks": row.streak_loaded_weeks, "verdict": row.streak_verdict}
                        for row in congestion_streak_lines(load_slots, **load_kwargs)],
            "venues": _venue_rows(repo, season_id, as_of=as_of),
            "spans": [{"club": load_names[row.span_team_id],
                       "first_on": row.span_first_on.isoformat(),
                       "last_on": row.span_last_on.isoformat(),
                       "days": row.span_days, "fixtures": row.span_fixtures,
                       "competitions": list(row.span_competitions), "density_basis_points":
                           row.span_density_basis_points,
                       "longest_gap_days": row.span_longest_gap_days, "verdict": row.span_verdict}
                      for row in club_span_lines(load_slots)],
            "weekdays": [{"weekday": row.weekday_name, "fixtures": row.weekday_fixtures,
                          "clubs": row.weekday_clubs,
                          "competitions": list(row.weekday_competitions), "share_basis_points":
                              row.weekday_share_basis_points, "verdict": row.weekday_verdict}
                         for row in weekday_load_lines(load_slots)],
            "months": [{"month_start": row.monthload_start.isoformat(),
                        "fixtures": row.monthload_fixtures,
                        "clubs": row.monthload_clubs,
                        "competitions": list(row.monthload_competitions),
                        "share_basis_points":
                            row.monthload_share_basis_points,
                        "busiest_club_fixtures":
                            row.monthload_busiest_club_fixtures,
                        "verdict": row.monthload_verdict}
                       for row in month_load_lines(load_slots)]}


def _venue_rows(repo: Repository, season_id: int, *, as_of: str) -> list[dict[str, object]]:
    """Venue load across the season's competitions.

    Fixtures without a venue cannot clash and are excluded;
    every named venue is judged on its combined calendar.
    """
    venue_day = parse_date(as_of, field="as_of").isoformat()
    venue_rows = repo.store.query("SELECT v.name AS venue, d.name AS competition, f.scheduled_on"
        " FROM fixtures f JOIN divisions d ON d.id = f.division_id"
        " JOIN venues v ON v.id = f.venue_id" " WHERE d.season_id = ? AND f.scheduled_on >= ?"
        " AND f.status IN ('scheduled', 'confirmed', 'postponed',"
        " 'played', 'forfeited') ORDER BY f.scheduled_on, f.id", (season_id, venue_day))
    if not venue_rows:
        return []  # no venue fixtures to clash
    venue_fixtures = sorted({(str(row["venue"]), str(row["competition"]),
         parse_date(str(row["scheduled_on"]), field="scheduled_on"))
        for row in venue_rows})
    return [{"venue": row.venue_name, "fixtures": row.venue_fixtures,
             "competitions": list(row.venue_competitions), "same_day": row.venue_same_day,
             "busiest_week": row.venue_busiest_week.isoformat(),
             "busiest_week_fixtures": row.venue_busiest_week_fixtures, "verdict": row.venue_verdict}
            for row in venue_clash_lines(venue_fixtures)]


def season_congestion_risk(repo: Repository, season_id: int, *, as_of: str,
                           min_rest_days: int = 2, max_per_week: int = 3,
                           cup_competition: str = "Cup", playoff_competition: str = "Playoffs"
                           ) -> dict[str, object]:
    """Postponement risk per club across league, cup and playoffs."""
    risk_slots, risk_names = _season_club_slots(repo, season_id, as_of=as_of)
    if not risk_slots:
        raise RefusalError("congestion_risk_no_fixtures",
                           f"season {season_id} has no fixtures from {as_of}")
    risk_lines = congestion_risk_lines(
        risk_slots, min_rest_days=min_rest_days, max_per_week=max_per_week,
        cup_competition=cup_competition, playoff_competition=playoff_competition)
    return {"season_id": season_id, "as_of": as_of,
            "min_rest_days": min_rest_days, "max_per_week": max_per_week,
            "clubs_at_risk": sum(1 for row in risk_lines
                                 if row.risk_verdict == "postpone"),
            "clubs": [{"club": risk_names[row.risk_team_id], "score": row.risk_score,
                       "rest_breaches": row.risk_rest_breaches,
                       "cross_competition_breaches": row.risk_cross_breaches,
                       "overloaded_weeks": row.risk_overloaded_weeks,
                       "busiest_week_total": row.risk_busiest_total,
                       "worst_shortfall_days": row.risk_worst_shortfall_days,
                       "verdict": row.risk_verdict} for row in risk_lines],
            "mix": [{"club": risk_names[row.mix_team_id], "fixtures": row.mix_total,
                     "league_basis_points": row.mix_league_basis_points,
                     "cup_basis_points": row.mix_cup_basis_points,
                     "playoff_basis_points": row.mix_playoff_basis_points,
                     "competitions": row.mix_competitions, "verdict": row.mix_verdict}
                    for row in competition_mix_lines(risk_slots, cup_competition=cup_competition,
                        playoff_competition=playoff_competition)],
            "rest_gaps": [{"club": risk_names[row.gap_team_id], "fixtures": row.gap_fixtures,
                           "same_day": row.gap_same_day, "one_day": row.gap_one_day,
                           "two_days": row.gap_two_days, "three_plus": row.gap_three_plus,
                           "mean_basis_points": row.gap_mean_basis_points,
                           "verdict": row.gap_verdict}
                          for row in rest_gap_lines(risk_slots, min_rest_days=min_rest_days)],
            "competition_pairs": [{"from_competition": row.pair_from_competition,
                "to_competition": row.pair_to_competition, "gaps": row.pair_gaps,
                "minimum_gap_days": row.pair_minimum_gap_days,
                "mean_gap_basis_points": row.pair_mean_gap_basis_points,
                "breaches": row.pair_breaches, "verdict": row.pair_verdict}
                for row in competition_pair_lines(risk_slots, min_rest_days=min_rest_days)],
            "postponement_candidates": [{"club": risk_names[row.candidate_team_id],
                "competition": row.candidate_competition, "on": row.candidate_on.isoformat(),
                "relief": row.candidate_relief, "breaches_removed": row.candidate_breaches_removed,
                "week_total": row.candidate_week_total}
                for row in postponement_candidates(risk_slots, min_rest_days=min_rest_days,
                    max_per_week=max_per_week, cup_competition=cup_competition,
                    playoff_competition=playoff_competition)],
            "summary": _summary_row(risk_slots, risk_names, min_rest_days=min_rest_days,
                                    max_per_week=max_per_week, cup_competition=cup_competition,
                                    playoff_competition=playoff_competition)}


def _summary_row(slots: list[CupFixtureSlot], names: dict[int, str], *,
                 min_rest_days: int, max_per_week: int,
                 cup_competition: str, playoff_competition: str) -> dict[str, object]:
    """Season congestion summary as a plain board row."""
    summary = congestion_summary(slots, min_rest_days=min_rest_days, max_per_week=max_per_week,
        cup_competition=cup_competition, playoff_competition=playoff_competition)
    return {"clubs": summary.summary_clubs, "fixtures": summary.summary_fixtures,
            "competitions": list(summary.summary_competitions),
            "clubs_overloaded": summary.summary_clubs_overloaded,
            "clubs_at_risk": summary.summary_clubs_at_risk,
            "rest_breaches": summary.summary_rest_breaches,
            "cross_competition_breaches": summary.summary_cross_breaches,
            "overloaded_weeks": summary.summary_overloaded_weeks,
            "worst_club": names[summary.summary_worst_club_id],
            "worst_score": summary.summary_worst_score, "verdict": summary.summary_verdict}


def season_official_double_duty(repo: Repository, season_id: int, *,
                                as_of: str, min_rest_days: int = 1,
                                max_per_week: int = 3) -> dict[str, object]:
    """Double-duty verdicts for officials appointed in the season.

    Confirmed and completed appointments from ``as_of`` count;
    offered, declined and no-show appointments are not duty yet
    or never were.  A season with no such appointments refuses.
    """
    repo.get("season", season_id)
    duty_from = parse_date(as_of, field="as_of").isoformat()
    duty_rows = repo.store.query("SELECT a.official_id, a.assignment_role, o.full_name,"
        " f.scheduled_on, d.name AS competition" " FROM official_assignments a"
        " JOIN officials o ON o.id = a.official_id" " JOIN fixtures f ON f.id = a.fixture_id"
        " JOIN divisions d ON d.id = f.division_id" " WHERE d.season_id = ? AND f.scheduled_on >= ?"
        " AND a.status IN ('confirmed', 'completed')"
        " ORDER BY a.official_id, f.scheduled_on, a.id", (season_id, duty_from))
    if not duty_rows:
        raise RefusalError("double_duty_no_appointments",
            f"season {season_id} has no confirmed appointments from {as_of}")
    duty_names = {int(row["official_id"]): str(row["full_name"])
                  for row in duty_rows}
    duty_slots = [DutySlot(duty_official_id=int(row["official_id"]),
        duty_competition=str(row["competition"]),
        duty_on=parse_date(str(row["scheduled_on"]), field="scheduled_on"),
        duty_role=str(row["assignment_role"])) for row in duty_rows]
    duty_lines = double_duty_lines(duty_slots, min_rest_days=min_rest_days,
                                   max_per_week=max_per_week)
    return {"season_id": season_id, "as_of": as_of,
            "min_rest_days": min_rest_days, "max_per_week": max_per_week,
            "officials_overloaded": sum(1 for row in duty_lines
                if row.double_verdict == "overloaded"),
            "officials": [{"official": duty_names[row.double_official_id],
                           "duties": row.double_duties,
                           "competitions": list(row.double_competitions),
                           "same_day": row.double_same_day, "cross_competition_days":
                               row.double_cross_competition_days,
                           "rest_breaches": row.double_rest_breaches,
                           "busiest_week": row.double_busiest_week.isoformat(),
                           "busiest_week_duties":
                               row.double_busiest_week_duties, "verdict": row.double_verdict}
                          for row in duty_lines],
            "weeks": [{"official": duty_names[row.dutyweek_official_id],
                       "week_start": row.dutyweek_week_start.isoformat(),
                       "duties": row.dutyweek_duties,
                       "competitions": list(row.dutyweek_competitions),
                       "same_day": row.dutyweek_same_day, "verdict": row.dutyweek_verdict}
                      for row in duty_week_lines(duty_slots, max_per_week=max_per_week)],
            "summary": _duty_summary_row(duty_slots, duty_names, min_rest_days=min_rest_days,
                                         max_per_week=max_per_week),
            "roles": [{"role": row.roleload_role, "duties": row.roleload_duties,
                       "officials": row.roleload_officials,
                       "competitions": list(row.roleload_competitions),
                       "same_day": row.roleload_same_day,
                       "share_basis_points": row.roleload_share_basis_points,
                       "verdict": row.roleload_verdict}
                      for row in role_load_lines(duty_slots)],
            "rest": [{"official": duty_names[row.restline_official_id],
                      "duties": row.restline_duties,
                      "minimum_gap_days": row.restline_minimum_gap_days, "mean_gap_basis_points":
                          row.restline_mean_gap_basis_points, "breaches": row.restline_breaches,
                      "cross_competition_breaches":
                          row.restline_cross_competition_breaches, "verdict": row.restline_verdict}
                     for row in official_rest_lines(duty_slots, min_rest_days=min_rest_days)]}

def _duty_summary_row(slots: list[DutySlot], names: dict[int, str], *, min_rest_days: int,
                      max_per_week: int) -> dict[str, object]:
    """Official duty summary as a plain board row."""
    summary = duty_summary(slots, min_rest_days=min_rest_days, max_per_week=max_per_week)
    return {"officials": summary.dutysummary_officials, "duties": summary.dutysummary_duties,
            "competitions": list(summary.dutysummary_competitions),
            "overloaded": summary.dutysummary_overloaded,
            "stretched": summary.dutysummary_stretched, "same_day": summary.dutysummary_same_day,
            "cross_competition_days": summary.dutysummary_cross_days,
            "rest_breaches": summary.dutysummary_rest_breaches,
            "worst_official": names[summary.dutysummary_worst_official_id],
            "verdict": summary.dutysummary_verdict}
