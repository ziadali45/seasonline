"""Live welfare boards from locked sheets and stored clearances.

Minutes derive from locked team sheets, division match lengths
and substitution events -- the stored record -- never from a
minutes column that does not exist.  A season with no locked
sheets refuses rather than reporting every player rested.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.matchday_sheets import parse_player_ids
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_DIVISION_JOIN
from seasonline.timeutil import parse_date
from seasonline.welfare import (
    AppearanceFact,
    NamingFact,
    congestion_lines,
    derive_appearances,
    load_lines,
    player_rest_lines,
)
from seasonline.welfare_squad import rotation_lines


def _season_appearances(repo: Repository, season_id: int, *,
                        as_of: str) -> tuple[list[AppearanceFact], dict[int, str]]:
    """Derived appearances and player names for a season to a date."""
    welfare_season = repo.get("season", season_id)
    _ = welfare_season["starts_on"]
    welfare_day = parse_date(as_of, field="as_of").isoformat()
    welfare_sheets = repo.store.query(
        "SELECT ts.team_id, ts.starters, ts.substitutes, f.id AS fixture_id,"
        " f.scheduled_on, d.name AS competition, d.match_minutes"
        " FROM team_sheets ts JOIN fixtures f ON f.id = ts.fixture_id"
        + FIXTURE_DIVISION_JOIN  # locked sheets
        + " WHERE d.season_id = ? AND ts.status = 'locked' AND f.scheduled_on <= ?"
        " ORDER BY f.scheduled_on, ts.id", (season_id, welfare_day))
    if not welfare_sheets:
        raise RefusalError("welfare_no_locked_sheets",
            f"season {season_id} has no locked team sheets to {as_of}")
    welfare_changes: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    for change_row in repo.store.query(
            "SELECT e.fixture_id, e.team_id, e.minute, e.detail FROM match_events e"
            " JOIN fixtures f ON f.id = e.fixture_id" + FIXTURE_DIVISION_JOIN  # changes
            + " WHERE d.season_id = ? AND e.event_type = 'substitution'"
            " AND e.status != 'void' AND f.scheduled_on <= ?"
            " ORDER BY e.fixture_id, e.minute, e.id", (season_id, welfare_day)):
        change_parts = dict(part.split("=", 1) for part in
                            str(change_row["detail"] or "").split() if "=" in part)
        if "off" in change_parts and "on" in change_parts:
            welfare_changes.setdefault(
                (int(change_row["fixture_id"]), int(change_row["team_id"])), []).append(
                (int(change_parts["off"]), int(change_parts["on"]),
                 int(change_row["minute"])))
    welfare_namings: list[NamingFact] = []
    for sheet_row in welfare_sheets:
        welfare_on = parse_date(str(sheet_row["scheduled_on"]), field="scheduled_on")
        welfare_sub_on: dict[int, int] = {}
        welfare_sub_off: dict[int, int] = {}
        for off_id, on_id, minute in welfare_changes.get(
                (int(sheet_row["fixture_id"]), int(sheet_row["team_id"])), []):
            welfare_sub_off[off_id] = minute
            welfare_sub_on[on_id] = minute
        for welfare_role, welfare_ids in (
                ("starter", parse_player_ids(str(sheet_row["starters"]), field="starters")),
                ("bench", parse_player_ids(sheet_row["substitutes"], field="substitutes"))):
            for welfare_player in welfare_ids:
                welfare_namings.append(NamingFact(naming_player_id=welfare_player,
                    naming_on=welfare_on, naming_competition=str(sheet_row["competition"]),
                    naming_role=welfare_role,
                    naming_match_minutes=int(sheet_row["match_minutes"]),
                    naming_sub_on_minute=welfare_sub_on.get(welfare_player),
                    naming_sub_off_minute=welfare_sub_off.get(welfare_player)))
    welfare_names = {int(row["player_id"]): str(row["full_name"]) for row in repo.store.query(
        "SELECT DISTINCT r.player_id, p.full_name FROM registrations r"
        " JOIN players p ON p.id = r.player_id WHERE r.season_id = ?", (season_id,))}
    return list(derive_appearances(welfare_namings)), welfare_names


def _player_name(names: dict[int, str], player_id: int) -> str:
    """Registered name, or the id spelled out for a sheet-only player."""
    return names.get(player_id, f"player {player_id}")


def season_player_load(repo: Repository, season_id: int, *, as_of: str,
                       window_days: int = 28, max_minutes: int = 450,
                       max_appearances: int = 6) -> dict[str, object]:
    """Rolling-window minutes load per player to ``as_of``."""
    load_appearances, load_names = _season_appearances(repo, season_id, as_of=as_of)
    load_board = load_lines(load_appearances, as_of=parse_date(as_of, field="as_of"),
                            window_days=window_days, max_minutes=max_minutes,
                            max_appearances=max_appearances)
    return {"season_id": season_id, "as_of": as_of, "window_days":
            window_days,
            "max_minutes": max_minutes, "max_appearances": max_appearances,
            "players": len(load_board),
            "overloaded": sum(1 for row in load_board
                              if row.load_board_verdict == "overloaded"),
            "lines": [{"player": _player_name(load_names, row.load_player_id),
                       "appearances": row.load_appearances, "starts": row.load_starts,
                       "substitute_appearances": row.load_substitute_appearances,
                       "unused_bench": row.load_unused_bench, "minutes": row.load_minutes,
                       "competitions": list(row.load_competition_names),
                       "minutes_share_basis_points": row.load_minutes_share_basis_points,
                       "verdict": row.load_board_verdict} for row in load_board]}


def season_player_congestion(repo: Repository, season_id: int, *, as_of: str,
                             window_days: int = 7,
                             max_matches: int = 3) -> dict[str, object]:
    """Busiest match span per player across competitions."""
    congested_appearances, congested_names = _season_appearances(
        repo, season_id, as_of=as_of)
    congested_board = congestion_lines(congested_appearances, window_days=window_days,
                                       max_matches=max_matches)
    return {"season_id": season_id, "as_of": as_of, "window_days":
            window_days, "max_matches": max_matches, "players": len(congested_board),
            "congested": sum(1 for row in congested_board
                             if row.congested_board_verdict == "congested"),
            "lines": [{"player": _player_name(congested_names, row.congested_player_id),
                       "matches": row.congested_matches,
                       "busiest_starts_on": row.congested_busiest_starts_on.isoformat(),
                       "busiest_minutes": row.congested_busiest_minutes,
                       "competitions": list(row.congested_competition_names),
                       "verdict": row.congested_board_verdict} for row in congested_board]}


def season_player_rest(repo: Repository, season_id: int, *, as_of: str,
                       min_rest_days: int = 2) -> dict[str, object]:
    """Rest-day compliance per player across competitions."""
    rest_appearances, rest_names = _season_appearances(repo, season_id, as_of=as_of)
    rest_board = player_rest_lines(rest_appearances, min_rest_days=min_rest_days)
    return {"season_id": season_id, "as_of": as_of, "min_rest_days": min_rest_days,
            "players": len(rest_board),
            "breaching": sum(1 for row in rest_board
                             if row.rest_board_verdict == "breaching"),
            "lines": [{"player": _player_name(rest_names, row.rest_player_id),
                       "matches": row.rest_matches,
                       "minimum_gap_days": row.rest_minimum_gap_days,
                       "breaches": row.rest_breaches,
                       "cross_competition_breaches": row.rest_cross_competition_breaches,
                       "worst_shortfall_days": row.rest_worst_shortfall_days,
                       "verdict": row.rest_board_verdict} for row in rest_board]}


def team_rotation_depth(repo: Repository, team_id: int, *, season_id: int, as_of: str,
                        thin_starters: int = 13) -> dict[str, object]:
    """Rotation depth and welfare risk for one team's squad."""
    rotation_team = repo.get("team", team_id)
    rotation_season_row = repo.get("season", season_id)
    _ = rotation_season_row["name"]
    rotation_day = parse_date(as_of, field="as_of").isoformat()
    rotation_registered = [int(row["player_id"]) for row in repo.store.query(
        "SELECT player_id FROM registrations WHERE team_id = ? AND season_id = ?"
        " AND status = 'approved' ORDER BY player_id", (team_id, season_id))]
    if not rotation_registered:
        raise RefusalError("rotation_no_registered",
            f"team {team_id} has no approved registrations in season {season_id}")
    rotation_sheets = [(team_id, parse_player_ids(str(row["starters"]), field="starters"))
        for row in repo.store.query(  # locked team sheets
            "SELECT ts.starters FROM team_sheets ts"
            " JOIN fixtures f ON f.id = ts.fixture_id" + FIXTURE_DIVISION_JOIN
            + " WHERE ts.team_id = ? AND d.season_id = ? AND ts.status = 'locked'"
            " AND f.scheduled_on <= ? ORDER BY f.scheduled_on, ts.id",
            (team_id, season_id, rotation_day))]
    rotation_line = rotation_lines({team_id: rotation_registered}, rotation_sheets,
                                   thin_starters=thin_starters)[0]
    return {"team_id": team_id, "team": str(rotation_team["name"]),
            "season_id": season_id, "as_of": as_of, "thin_starters": thin_starters,
            "registered": rotation_line.rotation_registered,
            "sheets": rotation_line.rotation_sheets,
            "distinct_starters": rotation_line.rotation_distinct_starters,
            "ever_present": rotation_line.rotation_ever_present,
            "unused_registered": rotation_line.rotation_unused_registered,
            "top_share_basis_points": rotation_line.rotation_top_share_basis_points,
            "verdict": rotation_line.rotation_board_verdict}
