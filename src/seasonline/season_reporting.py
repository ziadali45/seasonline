"""Computed season reporting views: pace, forecast and milestones.

Rows are derived from stored fixtures, divisions and registrations at
an explicit ``as_of`` date; nothing here is a stored catalogue row and
nothing reads a wall clock.  Pure assessors judge plain values first,
then repository adapters gather the stored facts they need.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _reporting_dataclass
from datetime import date
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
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
