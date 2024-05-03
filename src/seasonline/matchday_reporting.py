"""Computed matchday reporting views: readiness and scoring boards.

A matchday board is derived at an explicit date from fixtures, team
sheets, official assignments and venue bookings; no board row is
stored.  Pure assessors judge plain fixture facts first, then the
repository adapters gather those facts for one matchday.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _matchday_dataclass
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_DIVISION_JOIN
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict


class MatchdayFixtureFacts(NamedTuple):
    """Stored facts about one fixture on the matchday board."""

    board_fixture_id: int  # fixture judged on the board
    kickoff_at: str  # kickoff time ordering the board
    fixture_status: str  # scheduled, confirmed, played and friends
    sheets_locked: int  # locked team sheets, zero to two
    officials_confirmed: int  # confirmed official assignments
    venue_booked: bool  # a confirmed venue booking covers the fixture


@_matchday_dataclass(slots=True, frozen=True)
class MatchdayFixtureLine:
    """One fixture's readiness line on the matchday board."""

    board_fixture_id: int  # fixture this line judges
    kickoff_at: str  # kickoff carried into the board
    readiness_state: str  # ready, blocked or already_played
    fixture_blockers: tuple[str, ...]  # coded blockers for this fixture


@_matchday_dataclass(frozen=True, slots=True)
class MatchdayBoard(BlockerVerdict):
    """Matchday readiness: which fixtures can actually kick off."""

    fixture_lines: tuple[MatchdayFixtureLine, ...]
    ready_fixture_ids: tuple[int, ...]  # fixtures clear to kick off
    blocked_fixture_ids: tuple[int, ...]  # fixtures with blockers
    readiness_basis_points: int  # ready share of unplayed fixtures


def assess_matchday_board(*, fixtures: Iterable[MatchdayFixtureFacts],
                          required_officials: int = 1) -> MatchdayBoard:
    """Judge matchday readiness fixture by fixture.

    An unplayed fixture is ready only with both team sheets locked,
    at least ``required_officials`` confirmed officials and a venue
    booking; each missing leg is a coded blocker naming the fixture,
    so a secretary sees exactly what to chase before kickoff.
    Played and forfeited fixtures read ``already_played`` and never
    block the board.
    """
    require_input(required_officials >= 0, "matchday_officials",
                  "required officials must not be negative")
    board_lines: list[MatchdayFixtureLine] = []
    ready_ids: list[int] = []
    blocked_ids: list[int] = []
    board_blockers: list[str] = []
    unplayed = 0
    for facts in sorted(fixtures, key=lambda row: (row.kickoff_at,
                                                   row.board_fixture_id)):
        require_input(0 <= facts.sheets_locked <= 2, "matchday_sheets",
                      "locked sheets must lie between zero and two")
        require_input(facts.officials_confirmed >= 0, "matchday_confirmed",
                      "confirmed officials must not be negative")
        already_played = facts.fixture_status in (
            "played", "forfeited", "abandoned")
        if already_played:
            board_lines.append(MatchdayFixtureLine(board_fixture_id=facts.board_fixture_id,
                kickoff_at=facts.kickoff_at,
                readiness_state="already_played", fixture_blockers=()))
            continue  # played fixtures never block the board
        unplayed += 1
        fixture_blockers: list[str] = []  # coded blockers for this fixture
        if facts.sheets_locked < 2:
            fixture_blockers.append(f"sheets_locked:{facts.board_fixture_id}:{facts.sheets_locked}/2")
        if facts.officials_confirmed < required_officials:
            fixture_blockers.append(
                f"officials_confirmed:{facts.board_fixture_id}:"
                f"{facts.officials_confirmed}/{required_officials}")  # crew short
        if not facts.venue_booked:
            fixture_blockers.append(f"venue_unbooked:{facts.board_fixture_id}")
        readiness_state = "blocked" if fixture_blockers else "ready"
        if fixture_blockers:
            blocked_ids.append(facts.board_fixture_id)
            board_blockers.extend(fixture_blockers)
        if not fixture_blockers:
            ready_ids.append(facts.board_fixture_id)
        board_lines.append(MatchdayFixtureLine(
            facts.board_fixture_id, facts.kickoff_at, readiness_state,
            tuple(fixture_blockers)))  # unplayed fixture line
    return MatchdayBoard(
        fixture_lines=tuple(board_lines), ready_fixture_ids=tuple(ready_ids),
        blocked_fixture_ids=tuple(blocked_ids),
        readiness_basis_points=basis_points_of(len(ready_ids), unplayed),
        blockers=tuple(board_blockers))


def matchday_board(repo: Repository, *, on: str,
                   division_id: int | None = None,
                   required_officials: int = 1) -> dict[str, object]:
    """Readiness board for every fixture on one date.

    Sheets count only when locked, officials only when confirmed,
    and a venue booking only when confirmed for the fixture's venue
    and date; cancelled fixtures leave the board entirely.
    """
    board_day = parse_date(on, field="on")  # explicit matchday date
    if division_id is not None:
        repo.get("division", division_id)  # refuse unknown division
    fixture_rows = repo.store.query(
        "SELECT f.id AS fixture_id, f.kickoff_at, f.status,"
        " d.name AS division_name, ht.name AS home_team,"
        " at.name AS away_team, v.name AS venue_name,"
        " (SELECT COUNT(*) FROM team_sheets s WHERE s.fixture_id = f.id"
        " AND s.status = 'locked') AS sheets_locked,"
        " (SELECT COUNT(*) FROM official_assignments a"
        " WHERE a.fixture_id = f.id AND a.status = 'confirmed')"
        " AS officials_confirmed,"
        " EXISTS (SELECT 1 FROM venue_bookings b WHERE b.venue_id = f.venue_id"
        " AND b.booked_on = f.scheduled_on AND b.status = 'confirmed')"
        " AS venue_booked"
        " FROM fixtures f" + FIXTURE_DIVISION_JOIN +  # division names
        " JOIN teams ht ON ht.id = f.home_team_id"
        " JOIN teams at ON at.id = f.away_team_id"
        " LEFT JOIN venues v ON v.id = f.venue_id"
        " WHERE f.scheduled_on = ? AND f.status != 'cancelled'"
        " AND (? IS NULL OR f.division_id = ?)"
        " ORDER BY f.kickoff_at, f.id",  # kickoff order for the board
        (board_day.isoformat(), division_id, division_id))
    assessment = assess_matchday_board(
        required_officials=required_officials,
        fixtures=[MatchdayFixtureFacts(
            board_fixture_id=int(row["fixture_id"]),
            kickoff_at=str(row["kickoff_at"]),
            fixture_status=str(row["status"]),
            sheets_locked=int(row["sheets_locked"] or 0),
            officials_confirmed=int(row["officials_confirmed"] or 0),
            venue_booked=bool(row["venue_booked"]))
            for row in fixture_rows])
    names_by_fixture = {int(row["fixture_id"]): row for row in fixture_rows}
    board_report: dict[str, object] = {
        "on": board_day.isoformat(), "division_id": division_id,
        "required_officials": required_officials,
        "ready_fixture_ids": list(assessment.ready_fixture_ids),
        "blocked_fixture_ids": list(assessment.blocked_fixture_ids),
        "readiness_basis_points": assessment.readiness_basis_points,
        "blockers": list(assessment.blockers),  # every fixture blocker
        "fixtures": [{
            "fixture_id": line.board_fixture_id,
            "kickoff_at": line.kickoff_at,
            "division": names_by_fixture[line.board_fixture_id]["division_name"],
            "home_team": names_by_fixture[line.board_fixture_id]["home_team"],
            "away_team": names_by_fixture[line.board_fixture_id]["away_team"],
            "venue": names_by_fixture[line.board_fixture_id]["venue_name"],
            "state": line.readiness_state,
            "blockers": list(line.fixture_blockers)}
            for line in assessment.fixture_lines],
    }
    return board_report

# Scoring/workload live in matchday_scoring; re-exported here so
# matchday callers keep the one import home they already use.

# Scoring/workload live in matchday_scoring; re-exported here so
# matchday callers keep the one import home they already use.
from seasonline.matchday_scoring import (  # noqa: E402
    MatchdayResultFacts,
    MatchdayScoring,
    TeamWorkload,
    assess_matchday_scoring,
    assess_team_workload,
    matchday_scoring,
    team_workload,
)

__all__ = ["MatchdayResultFacts", "MatchdayScoring", "TeamWorkload",
           "assess_matchday_scoring", "assess_team_workload",
           "matchday_scoring", "team_workload"]
