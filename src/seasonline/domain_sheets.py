"""Team-sheet workflow: submit, lock and withdraw a matchday sheet.

Submission judges shape only -- counts, duplicates, captain, formation
-- so a sheet can be lodged while a clearance is still pending; the
kickoff lineup check (and locking, which runs it) judges whether every
named player may actually play.  One sheet per team per fixture, and a
locked sheet is the record the substitution rules reason over.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.matchday_sheets import (
    SheetLimits,
    format_player_ids,
    parse_player_ids,
    validate_sheet_shape,
)
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date

MAX_BENCH_NAMED = 7
FULL_SIDE_STARTERS = 11


def sheet_limits(division: Row) -> SheetLimits:
    """Sheet limits from a division row, refusing incoherent rosters."""
    roster_min = int(division["roster_min"])
    roster_max = int(division["roster_max"])
    if roster_max < roster_min:
        raise RefusalError(
            "division_roster_incoherent",
            f"roster_max {roster_max} below roster_min {roster_min}")
    return SheetLimits(min_starters=roster_min,
                       max_starters=min(FULL_SIDE_STARTERS, roster_max),
                       max_bench=MAX_BENCH_NAMED)


def fixture_team_ids(fixture: Row) -> tuple[int, int]:
    """(home, away) team ids of a fixture row, in that order."""
    return int(fixture["home_team_id"]), int(fixture["away_team_id"])


def require_playing_team(fixture: Row, team_id: int, code: str) -> None:
    """Refuse unless ``team_id`` is one of the fixture's two teams."""
    if team_id not in fixture_team_ids(fixture):
        raise RefusalError(code, f"team {team_id} is not playing this fixture")


@atomic("submit_team_sheet")
def submit_team_sheet(
    repo: Repository, fixture_id: int, *, team_id: int, starters: str,
    submitted_on: str, actor: str, at: str, substitutes: str = "",
    captain_player_id: int | None = None, formation: str | None = None,
    notes: str = "") -> Row:
    """Lodge one team's sheet for a fixture, shape judged exactly."""
    parse_date(submitted_on, field="submitted_on")
    fixture, division = repo.fixture_and_division(fixture_id)
    if fixture["status"] not in ("scheduled", "confirmed"):
        raise RefusalError("fixture_not_sheetable",
                           f"fixture is {fixture['status']}")
    require_playing_team(fixture, team_id, "sheet_team_not_playing")
    if submitted_on > str(fixture["scheduled_on"]):
        raise RefusalError(
            "sheet_submitted_late",
            f"sheet submitted {submitted_on} after fixture "
            f"{fixture['scheduled_on']}")
    starter_ids = parse_player_ids(starters, field="starters")
    bench_ids = parse_player_ids(substitutes, field="substitutes")
    shape = validate_sheet_shape(starter_ids, bench_ids, captain_player_id,
                                 formation, sheet_limits(division))
    if not shape.ok:
        raise RefusalError("sheet_shape_invalid",
                           "; ".join(shape.blockers))
    if shape.squad_size > int(division["roster_max"]):
        raise RefusalError(
            "sheet_squad_over_roster",
            f"squad {shape.squad_size} over roster_max "
            f"{division['roster_max']}")
    return repo.create(
        "team-sheet",
        {"fixture_id": fixture_id, "team_id": team_id,
         "submitted_on": submitted_on, "formation": shape.formation,
         "captain_player_id": captain_player_id,
         "starters": format_player_ids(starter_ids),
         "substitutes": format_player_ids(bench_ids) or None,
         "notes": notes or None},
        actor=actor, at=at, status="submitted")
