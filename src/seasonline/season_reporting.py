"""Computed season reporting views: pace, forecast and milestones.

Rows are derived from stored fixtures, divisions and registrations at
an explicit ``as_of`` date; nothing here is a stored catalogue row and
nothing reads a wall clock.  Pure assessors judge plain values first,
then repository adapters gather the stored facts they need.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _reporting_dataclass
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.timeutil import as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict


class DivisionFixtureCounts(NamedTuple):
    """Fixture counts for one division at the pace reading."""

    division_id: int  # division whose fixtures are counted
    division_name: str  # display name carried into the board
    total_fixtures: int  # non-cancelled fixtures in the division
    completed_fixtures: int  # played plus forfeited fixtures
    postponed_fixtures: int  # postponed and not yet rebooked


@_reporting_dataclass(slots=True, frozen=True)
class DivisionPaceLine:
    """One division measured against the season clock."""

    division_id: int  # division this pace line judges
    division_name: str  # division display name
    total_fixtures: int  # fixtures the division must complete
    completed_fixtures: int  # fixtures already completed
    remaining_fixtures: int  # total minus completed
    expected_completed: int
    delta_fixtures: int
    completion_basis_points: int
    state: str  # complete, behind, on_pace, ahead or not_started


@_reporting_dataclass(frozen=True, slots=True)
class SeasonPace(BlockerVerdict):
    """Season pace: elapsed share versus completed share per division."""

    season_days: int  # inclusive season window length
    elapsed_days: int  # inclusive days elapsed at as_of
    elapsed_basis_points: int
    lines: tuple[DivisionPaceLine, ...]
    total_fixtures: int  # summed over every division line
    completed_fixtures: int  # summed completed over divisions
    behind_division_ids: tuple[int, ...]


def assess_season_pace(*, starts_on: date, ends_on: date, as_of: date,
                       divisions: Iterable[DivisionFixtureCounts],
                       tolerance_fixtures: int = 1) -> SeasonPace:
    """Judge each division's completion against elapsed season time.

    Expected completion is the fixture total scaled by the elapsed
    share of the season window, floored so a division is only behind
    when whole fixtures are missing beyond ``tolerance_fixtures``.
    Before the start divisions read ``not_started``; after the end an
    unfinished division is behind by its whole remainder.
    """
    require_input(ends_on >= starts_on, "season_pace_window",
                  "season pace ends_on precedes starts_on")
    require_input(tolerance_fixtures >= 0, "season_pace_tolerance",
                  "season pace tolerance must not be negative")
    season_days = (ends_on - starts_on).days + 1
    raw_elapsed = (as_of - starts_on).days + 1
    elapsed_days = min(max(raw_elapsed, 0), season_days)
    lines: list[DivisionPaceLine] = []
    behind: list[int] = []
    pace_blockers: list[str] = []
    for counts in sorted(divisions, key=lambda row: row.division_id):
        require_input(counts.total_fixtures >= 0, "season_pace_total",
                      "division fixture total must not be negative")
        require_input(0 <= counts.completed_fixtures <= counts.total_fixtures,
                      "season_pace_completed",
                      "completed fixtures must lie within the division total")
        require_input(counts.postponed_fixtures >= 0, "season_pace_postponed",
                      "postponed fixtures must not be negative")
        expected = counts.total_fixtures * elapsed_days // season_days
        delta = counts.completed_fixtures - expected
        remaining = counts.total_fixtures - counts.completed_fixtures
        state = "on_pace"  # until a stronger pace state applies
        if remaining == 0 and counts.total_fixtures > 0:
            state = "complete"
        elif raw_elapsed <= 0:
            state = "not_started"
        elif delta < -tolerance_fixtures:
            state = "behind"
        elif delta > tolerance_fixtures:
            state = "ahead"
        if remaining > 0 and raw_elapsed > 0 and abs(delta) <= tolerance_fixtures:
            state = "on_pace"
        if state == "behind":
            behind.append(counts.division_id)
            pace_blockers.append(f"division_behind_pace:{counts.division_id}")
        lines.append(DivisionPaceLine(
            division_id=counts.division_id, division_name=counts.division_name,
            total_fixtures=counts.total_fixtures,
            completed_fixtures=counts.completed_fixtures,
            remaining_fixtures=remaining, expected_completed=expected,
            delta_fixtures=delta,
            completion_basis_points=basis_points_of(
                counts.completed_fixtures, counts.total_fixtures),
            state=state))
    return SeasonPace(
        season_days=season_days, elapsed_days=elapsed_days,
        elapsed_basis_points=basis_points_of(elapsed_days, season_days),
        lines=tuple(lines),
        total_fixtures=sum(line.total_fixtures for line in lines),
        completed_fixtures=sum(line.completed_fixtures for line in lines),
        behind_division_ids=tuple(behind), blockers=tuple(pace_blockers))


def season_pace(repo: Repository, season_id: int, *, as_of: str,
                tolerance_fixtures: int = 1) -> dict[str, object]:
    """Pace board for one season at ``as_of``, division by division.

    Cancelled fixtures leave the total (they will never be played);
    played and forfeited fixtures count as completed, postponed ones
    are named separately because they are the usual reason a division
    slips behind the season clock.
    """
    season_row = repo.get("season", season_id)
    reading_day = as_of_date(as_of)
    division_rows = repo.store.query(
        "SELECT d.id AS division_id, d.name AS division_name,"
        " SUM(f.id IS NOT NULL AND f.status != 'cancelled') AS total_fixtures,"
        " SUM(f.status IN ('played','forfeited')) AS completed_fixtures,"
        " SUM(f.status = 'postponed') AS postponed_fixtures"
        " FROM divisions d LEFT JOIN fixtures f ON f.division_id = d.id"
        " WHERE d.season_id = ? GROUP BY d.id, d.name ORDER BY d.id",
        (season_id,))  # one bound season for every division row
    assessment = assess_season_pace(
        starts_on=parse_date(str(season_row["starts_on"]), field="starts_on"),
        ends_on=parse_date(str(season_row["ends_on"]), field="ends_on"),
        as_of=reading_day,
        divisions=[DivisionFixtureCounts(
            division_id=int(row["division_id"]),
            division_name=str(row["division_name"]),
            total_fixtures=int(row["total_fixtures"] or 0),
            completed_fixtures=int(row["completed_fixtures"] or 0),
            postponed_fixtures=int(row["postponed_fixtures"] or 0))
            for row in division_rows],
        tolerance_fixtures=tolerance_fixtures)
    postponed_by_division = {
        int(row["division_id"]): int(row["postponed_fixtures"] or 0)
        for row in division_rows}
    pace_board: dict[str, object] = {
        "season_id": season_id, "season": season_row["name"],
        "as_of": reading_day.isoformat(),
        "season_days": assessment.season_days,
        "elapsed_days": assessment.elapsed_days,
        "elapsed_basis_points": assessment.elapsed_basis_points,
        "total_fixtures": assessment.total_fixtures,
        "completed_fixtures": assessment.completed_fixtures,
        "behind_division_ids": list(assessment.behind_division_ids),
        "blockers": list(assessment.blockers),
        "divisions": [{
            "division_id": line.division_id, "division": line.division_name,
            "total_fixtures": line.total_fixtures,
            "completed_fixtures": line.completed_fixtures,
            "remaining_fixtures": line.remaining_fixtures,
            "expected_completed": line.expected_completed,
            "delta_fixtures": line.delta_fixtures,
            "completion_basis_points": line.completion_basis_points,
            "postponed_fixtures": postponed_by_division.get(
                line.division_id, 0),
            "state": line.state} for line in assessment.lines],
    }
    return pace_board


@_reporting_dataclass(slots=True, frozen=True, eq=True)
class DivisionForecast(BlockerVerdict):
    """Whether a division's remaining rounds fit before season end."""

    remaining_fixtures: int  # fixtures still to play in the division
    remaining_rounds: int  # distinct rounds still to play
    projected_finish_on: date | None  # earliest honest finish date
    slack_days: int | None  # season end minus projected finish
    state: str  # complete, fits, tight or overruns


def assess_division_forecast(*, as_of: date, season_ends_on: date,
                             remaining_fixtures: int, remaining_rounds: int,
                             last_scheduled_on: date | None,
                             round_gap_days: int = 7,
                             tight_slack_days: int = 7) -> DivisionForecast:
    """Project a division finish from its remaining rounds.

    Rounds already scheduled finish on their last scheduled date;
    rounds beyond the calendar are spaced ``round_gap_days`` apart
    from the later of ``as_of`` and that last date, so the projection
    never assumes a round can be played in the past.  Slack inside
    ``tight_slack_days`` reads ``tight`` -- one postponement wave
    would push the division past the season end.
    """
    require_input(remaining_fixtures >= 0, "forecast_fixtures",
                  "remaining fixtures must not be negative")
    require_input(remaining_rounds >= 0, "forecast_rounds",
                  "remaining rounds must not be negative")
    require_input(round_gap_days >= 1, "forecast_gap",
                  "round gap must be at least one day")
    require_input(tight_slack_days >= 0, "forecast_tight_slack",
                  "tight slack must not be negative")
    require_input(remaining_rounds <= remaining_fixtures
                  or remaining_fixtures == 0, "forecast_round_fixtures",
                  "remaining rounds cannot exceed remaining fixtures")
    if remaining_fixtures == 0:
        return DivisionForecast(0, 0, None, None, "complete")
    anchor = max(as_of, last_scheduled_on or as_of)
    unscheduled_rounds = remaining_rounds - (1 if last_scheduled_on else 0)
    projected = anchor + timedelta(days=max(unscheduled_rounds, 0)
                                   * round_gap_days)
    if last_scheduled_on is not None and remaining_rounds <= 1:
        projected = last_scheduled_on
    slack = (season_ends_on - projected).days
    forecast_state = "fits"
    if slack < 0:
        forecast_state = "overruns"
    elif slack <= tight_slack_days:
        forecast_state = "tight"
    forecast_blockers = (("division_overruns_season",)
                         if forecast_state == "overruns" else ())
    return DivisionForecast(remaining_fixtures, remaining_rounds, projected,
                            slack, forecast_state, blockers=forecast_blockers)


def division_forecast(repo: Repository, division_id: int, *, as_of: str,
                      round_gap_days: int = 7) -> dict[str, object]:  # forecast board
    """Completion forecast for one division at ``as_of``.

    Remaining fixtures are scheduled, confirmed or postponed rows;
    their distinct round numbers are the rounds still to fit in, and
    the latest scheduled date anchors rounds already on the calendar.
    """
    division_row = repo.get("division", division_id)
    season_row = repo.get("season", int(division_row["season_id"]))
    forecast_day = as_of_date(as_of)
    remaining_row = repo.store.query_one(
        "SELECT COUNT(*) AS fixtures, COUNT(DISTINCT round_number) AS rounds,"
        " MAX(scheduled_on) AS last_scheduled_on FROM fixtures"
        " WHERE division_id = ? AND status IN ('scheduled','confirmed','postponed')",
        (division_id,)) or {}
    last_scheduled = remaining_row.get("last_scheduled_on")
    forecast = assess_division_forecast(
        as_of=forecast_day,
        season_ends_on=parse_date(str(season_row["ends_on"]), field="ends_on"),
        remaining_fixtures=int(remaining_row.get("fixtures") or 0),
        remaining_rounds=int(remaining_row.get("rounds") or 0),
        last_scheduled_on=(parse_date(str(last_scheduled),
                                      field="scheduled_on")  # anchor round date
                           if last_scheduled else None),
        round_gap_days=round_gap_days)  # operator spacing
    forecast_board: dict[str, object] = {
        "division_id": division_id, "division": division_row["name"],
        "season_id": int(division_row["season_id"]),
        "as_of": forecast_day.isoformat(),
        "season_ends_on": season_row["ends_on"],
        "remaining_fixtures": forecast.remaining_fixtures,
        "remaining_rounds": forecast.remaining_rounds,
        "last_scheduled_on": last_scheduled,
        "projected_finish_on": (forecast.projected_finish_on.isoformat()
                                if forecast.projected_finish_on else None),
        "slack_days": forecast.slack_days, "state": forecast.state,
        "blockers": list(forecast.blockers),
    }
    return forecast_board


class SeasonMilestone(NamedTuple):
    """One dated season milestone with its completion counts."""

    milestone_name: str  # stable milestone key, e.g. registration_close
    due_on: date | None  # date the milestone falls due, if scheduled
    done_count: int  # units already done toward the milestone
    total_count: int  # units the milestone needs in total


@_reporting_dataclass(frozen=True, eq=True, slots=True)
class MilestoneLine:
    """One milestone judged at the reading date."""

    milestone_name: str  # stable milestone key carried through
    due_on: date | None  # due date carried through, if any
    days_until_due: int | None  # signed days from as_of to due date
    completion_basis_points: int  # done share of total, floored
    milestone_state: str  # done, overdue, due_soon, upcoming, unscheduled


@_reporting_dataclass(eq=False, frozen=True, slots=True)
class SeasonMilestones(BlockerVerdict):
    """Milestone board: what is done, due soon or already overdue."""

    milestone_lines: tuple[MilestoneLine, ...]
    overdue_names: tuple[str, ...]  # milestones past due and unfinished
    due_soon_names: tuple[str, ...]  # milestones inside the warn window
    done_names: tuple[str, ...]  # milestones fully complete


def assess_season_milestones(*, as_of: date,
                             milestones: Iterable[SeasonMilestone],
                             warn_days: int = 14) -> SeasonMilestones:
    """Judge season milestones at ``as_of`` with a warning window.

    A milestone is ``done`` only when its done count reaches its
    total (a zero total is done by construction -- there was nothing
    to do); unfinished milestones past their date are ``overdue``
    blockers, inside ``warn_days`` they read ``due_soon``, and a
    milestone with no date yet reads ``unscheduled`` rather than
    pretending a deadline exists.
    """
    require_input(warn_days >= 0, "milestone_warn_days",
                  "milestone warn days must not be negative")
    milestone_lines: list[MilestoneLine] = []
    overdue: list[str] = []
    due_soon: list[str] = []
    done: list[str] = []
    milestone_blockers: list[str] = []
    seen_names: set[str] = set()
    for milestone in milestones:
        require_input(milestone.milestone_name not in seen_names,
                      "milestone_duplicate",
                      f"duplicate milestone {milestone.milestone_name!r}")
        seen_names.add(milestone.milestone_name)
        require_input(0 <= milestone.done_count <= milestone.total_count,
                      "milestone_counts",
                      "milestone done count must lie within its total")
        milestone_state = "upcoming"
        days_until = ((milestone.due_on - as_of).days
                      if milestone.due_on is not None else None)
        if milestone.done_count >= milestone.total_count:
            milestone_state = "done"
            done.append(milestone.milestone_name)
        elif days_until is None:
            milestone_state = "unscheduled"
        elif days_until < 0:
            milestone_state = "overdue"
            overdue.append(milestone.milestone_name)
            milestone_blockers.append(
                f"milestone_overdue:{milestone.milestone_name}")
        elif days_until <= warn_days:
            milestone_state = "due_soon"
            due_soon.append(milestone.milestone_name)
        if (milestone.done_count < milestone.total_count
                and days_until is not None and days_until > warn_days):
            milestone_state = "upcoming"  # beyond the warning window
        milestone_lines.append(MilestoneLine(
            milestone_name=milestone.milestone_name,
            due_on=milestone.due_on, days_until_due=days_until,
            completion_basis_points=basis_points_of(milestone.done_count,
                                                   milestone.total_count),
            milestone_state=milestone_state))
    return SeasonMilestones(
        milestone_lines=tuple(milestone_lines),
        overdue_names=tuple(overdue), due_soon_names=tuple(due_soon),
        done_names=tuple(done), blockers=tuple(milestone_blockers))


def season_milestones(repo: Repository, season_id: int, *, as_of: str,
                      warn_days: int = 14) -> dict[str, object]:
    """Milestone board for one season at ``as_of``.

    Milestones are registration close (approved registrations against
    active teams), first and last fixture dates, playoff brackets
    seeded, and honours ceremonies held -- each derived from stored
    rows, never from a stored milestone catalogue.
    """
    milestone_season = repo.get("season", season_id)
    milestone_day = as_of_date(as_of)
    def season_scalar(sql: str) -> int:
        return repo.store.scalar_int(sql, (season_id,))

    fixture_join = (" FROM fixtures f JOIN divisions d"
                    " ON d.id = f.division_id WHERE d.season_id = ?")
    bracket_join = (" FROM playoff_brackets b JOIN divisions d"
                    " ON d.id = b.division_id WHERE d.season_id = ?")
    counts_row: dict[str, object] = {
        "approved_registrations": season_scalar(
            "SELECT COUNT(*) FROM registrations r JOIN teams t"
            " ON t.id = r.team_id JOIN divisions d ON d.id = t.division_id"
            " WHERE d.season_id = ? AND r.status = 'approved'"),
        "active_teams": season_scalar(
            "SELECT COUNT(*) FROM teams t JOIN divisions d"
            " ON d.id = t.division_id WHERE d.season_id = ?"
            " AND t.status = 'active'"),
        "completed_fixtures": season_scalar(
            "SELECT COUNT(*)" + fixture_join
            + " AND f.status IN ('played','forfeited')"),
        "total_fixtures": season_scalar(
            "SELECT COUNT(*)" + fixture_join + " AND f.status != 'cancelled'"),
        "seeded_brackets": season_scalar(
            "SELECT COUNT(*)" + bracket_join
            + " AND b.status IN ('seeded','active','complete')"),
        "total_brackets": season_scalar("SELECT COUNT(*)" + bracket_join),
        "held_ceremonies": season_scalar(
            "SELECT COUNT(*) FROM honours_ceremonies h"
            " WHERE h.season_id = ? AND h.status = 'held'"),
        "total_ceremonies": season_scalar(
            "SELECT COUNT(*) FROM honours_ceremonies h WHERE h.season_id = ?"),
    }
    fixture_dates = repo.store.query_one(
        "SELECT MIN(f.scheduled_on) AS first_on,"
        " MAX(f.scheduled_on) AS last_on" + fixture_join
        + " AND f.status != 'cancelled'", (season_id,)) or {}
    counts_row["first_fixture_on"] = fixture_dates.get("first_on")
    counts_row["last_fixture_on"] = fixture_dates.get("last_on")

    def milestone_date(value: object) -> date | None:
        return parse_date(str(value), field="milestone_on") if value else None

    milestone_assessment = assess_season_milestones(
        as_of=milestone_day, warn_days=warn_days, milestones=(
            SeasonMilestone("registration_close",
                milestone_date(milestone_season["registration_closes_on"]),
                int(counts_row.get("approved_registrations") or 0),
                max(int(counts_row.get("active_teams") or 0),
                    int(counts_row.get("approved_registrations") or 0))),
            SeasonMilestone("fixtures_complete",
                milestone_date(counts_row.get("last_fixture_on")),
                int(counts_row.get("completed_fixtures") or 0),
                int(counts_row.get("total_fixtures") or 0)),
            SeasonMilestone("playoffs_seeded", milestone_date(milestone_season["ends_on"]),
                int(counts_row.get("seeded_brackets") or 0),
                int(counts_row.get("total_brackets") or 0)),
            SeasonMilestone("honours_held", milestone_date(milestone_season["ends_on"]),
                int(counts_row.get("held_ceremonies") or 0),
                int(counts_row.get("total_ceremonies") or 0))))
    milestone_board: dict[str, object] = {
        "season_id": season_id, "season": milestone_season["name"],
        "as_of": milestone_day.isoformat(), "warn_days": warn_days,
        "first_fixture_on": counts_row.get("first_fixture_on"),
        "overdue": list(milestone_assessment.overdue_names),
        "due_soon": list(milestone_assessment.due_soon_names),
        "done": list(milestone_assessment.done_names),
        "blockers": list(milestone_assessment.blockers),
        "milestones": [{
            "name": line.milestone_name,
            "due_on": line.due_on.isoformat() if line.due_on else None,
            "days_until_due": line.days_until_due,
            "completion_basis_points": line.completion_basis_points,  # milestone share
            "state": line.milestone_state} for line in milestone_assessment.milestone_lines],
    }
    return milestone_board
