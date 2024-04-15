"""Season milestone board: dated checkpoints judged at ``as_of``.

Registration close, fixture completion, playoff seeding and honours
are derived from stored rows at an explicit date; nothing here is a
stored catalogue row and nothing reads a wall clock.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _reporting_dataclass
from datetime import date
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.timeutil import as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict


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
    counts_row: dict[str, int] = {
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
    first_fixture_on = fixture_dates.get("first_on")
    last_fixture_on = fixture_dates.get("last_on")

    def milestone_date(value: object) -> date | None:
        return parse_date(str(value), field="milestone_on") if value else None

    milestone_assessment = assess_season_milestones(
        as_of=milestone_day, warn_days=warn_days, milestones=(
            SeasonMilestone("registration_close",
                milestone_date(milestone_season["registration_closes_on"]),
                counts_row["approved_registrations"],
                max(int(counts_row.get("active_teams") or 0),
                    counts_row["approved_registrations"])),
            SeasonMilestone("fixtures_complete",
                milestone_date(last_fixture_on),
                counts_row["completed_fixtures"],
                counts_row["total_fixtures"]),
            SeasonMilestone("playoffs_seeded", milestone_date(milestone_season["ends_on"]),
                counts_row["seeded_brackets"],
                counts_row["total_brackets"]),
            SeasonMilestone("honours_held", milestone_date(milestone_season["ends_on"]),
                counts_row["held_ceremonies"],
                counts_row["total_ceremonies"])))
    milestone_board: dict[str, object] = {
        "season_id": season_id, "season": milestone_season["name"],
        "as_of": milestone_day.isoformat(), "warn_days": warn_days,
        "first_fixture_on": first_fixture_on,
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
