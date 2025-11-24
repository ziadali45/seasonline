"""Live adapters binding cup and movement engines to stored rows.

The pure engines reason over plain slots, entrants and tables; this
module is the one place that reads repository rows into those
values.  A club playing a league and a cup at once is one
``club_name`` (falling back to the team name) fielding a team in
more than one division of the season, and the competition a
fixture belongs to is its division's name -- so a cup division
named ``Cup`` beside a league division is judged on the combined
calendar exactly as the engines promise.  Nothing here writes.
"""

from __future__ import annotations

from seasonline.board_shapes import season_board
from seasonline.cup_adapters import (
    season_cup_entry,
    season_cup_groups,
    season_cup_pots,
)
from seasonline.cup_planning import CupFixtureSlot, congestion_profile
from seasonline.cup_rebooking import (
    LeagueFixture,
    RebookLine,
    rebooking_plan,
)
from seasonline.cup_rest import (
    displacement_lines,
    rest_summaries,
    rest_violations,
)
from seasonline.errors import RefusalError
from seasonline.movement_adapters import (
    division_movement,
    season_composition,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_TEAMS_JOIN, FIXTURES_WITH_DIVISION, SEASON_WHERE
from seasonline.store import Row
from seasonline.timeutil import parse_date


def _season_fixture_rows(repo: Repository, season_id: int, *, as_of: str) -> list[Row]:
    """Season fixtures from ``as_of`` with division and club names.

    Cancelled and abandoned fixtures leave the calendar;
    everything else counts, played or still to play, because
    congestion already suffered is part of the load judged.
    """
    _season, season_day = repo.season_at(season_id, as_of)
    season_from_day = season_day.isoformat()
    return repo.store.query("SELECT f.id AS fixture_id, f.scheduled_on,"
        " d.name AS competition,"
        " h.id AS home_id, h.name AS home_name, h.club_name AS home_club,"
        " a.id AS away_id, a.name AS away_name, a.club_name AS away_club"
        + FIXTURES_WITH_DIVISION + FIXTURE_TEAMS_JOIN
        + SEASON_WHERE + " AND f.scheduled_on >= ?"
        " AND f.status IN ('scheduled','confirmed','postponed',"
        " 'played','forfeited') ORDER BY f.scheduled_on, f.id", (season_id, season_from_day))


def season_cup_displacement(repo: Repository, season_id: int, *,
                            as_of: str, cup_competition: str = "Cup", min_gap_days: int = 3,
                            horizon_days: int = 42) -> dict[str, object]:
    """League fixtures displaced by cup ties, with rebooking dates.

    Every non-cup division is league for this board, however
    many divisions the season fields, so a cup tie in one
    division displaces league fixtures in another for the same
    club.  Clubs key on the smallest team id they field, as on
    the congestion board, and proposals reserve their dates in
    fixture order so the cascade cannot double-book a club.
    A season with no league fixtures from ``as_of`` refuses.
    """
    season_displacement_rows = _season_fixture_rows(repo, season_id, as_of=as_of)
    club_ids: dict[str, int] = {}
    club_names: dict[int, str] = {}

    def club_key(row: Row, side: str) -> int:
        season_club = str(row[f"{side}_club"] or row[f"{side}_name"])
        team_id = int(row[f"{side}_id"])
        club_ids[season_club] = min(club_ids.get(season_club, team_id), team_id)
        club_names[club_ids[season_club]] = season_club
        return club_ids[season_club]

    season_displacement_slots: list[CupFixtureSlot] = []
    season_displacement_fixtures: list[LeagueFixture] = []
    fixture_divisions: dict[int, str] = {}
    season_seen_slots: set[tuple[int, str, str]] = set()
    for row in season_displacement_rows:
        season_competition = (cup_competition
                       if str(row["competition"]) == cup_competition
                       else "league")
        home_key, away_key = club_key(row, "home"), club_key(row, "away")
        for season_team_key in (home_key, away_key):
            season_slot_key = (season_team_key, season_competition, str(row["scheduled_on"]))
            if season_slot_key not in season_seen_slots:
                season_seen_slots.add(season_slot_key)
                season_displacement_slots.append(CupFixtureSlot(
                    slot_team_id=season_team_key, slot_competition=season_competition,
                    slot_on=parse_date(str(row["scheduled_on"]), field="scheduled_on")))
        if season_competition == "league":
            fixture_divisions[int(row["fixture_id"])] = str(
                row["competition"])
            season_displacement_fixtures.append(LeagueFixture(
                fixture_id=int(row["fixture_id"]), home_team_id=home_key, away_team_id=away_key,
                fixture_on=parse_date(str(row["scheduled_on"]), field="scheduled_on")))
    if not season_displacement_fixtures:
        raise RefusalError("displacement_no_league_fixtures",
            f"season {season_id} has no league fixtures from {as_of}")
    displacement_plan = rebooking_plan(season_displacement_fixtures, season_displacement_slots,
                          cup_competition=cup_competition, min_gap_days=min_gap_days,
                          horizon_days=horizon_days)
    displacement_lines = _displacement_lines(displacement_plan, club_names, fixture_divisions)
    summary = _displacement_summary(displacement_lines)
    return season_board(
        season_id, as_of, cup_competition=cup_competition,
        min_gap_days=min_gap_days, horizon_days=horizon_days,
        league_fixtures=summary["league_fixtures"],
        displaced=summary["displaced"], rebooked=summary["rebooked"],
        no_slot=summary["no_slot"],
        worst_delay_days=summary["worst_delay_days"],
        divisions=summary["divisions"], fixtures=displacement_lines)


def _displacement_lines(plan: tuple[RebookLine, ...], club_names: dict[int, str],
                        fixture_divisions: dict[int, str]
                        ) -> list[dict[str, object]]:
    """Rebooking plan lines with club and division names beside them."""
    return [{
        "fixture_id": line.rebook_fixture_id, "division": fixture_divisions[line.rebook_fixture_id],
        "home_club": club_names[line.rebook_home_team_id],
        "away_club": club_names[line.rebook_away_team_id],
        "original_on": line.rebook_original_on.isoformat(), "status": line.rebook_status,
        "proposed_on": (line.rebook_proposed_on.isoformat()
                        if line.rebook_proposed_on else None), "delay_days": line.rebook_delay_days,
        "cup_on": (line.rebook_cup_on.isoformat()
                   if line.rebook_cup_on else None),} for line in plan]


def _displacement_summary(lines: list[dict[str, object]]
                          ) -> dict[str, object]:
    """Season and per-division displacement roll-up.

    A multi-division season reads displacement division by
    division -- which league absorbs the cup squeeze, its
    worst rebooking delay, and where no clean date exists --
    beside the season totals the board already reported.
    """
    divisions: dict[str, dict[str, object]] = {}
    for line in lines:
        summary = divisions.setdefault(str(line["division"]), {
            "division": line["division"], "league_fixtures": 0,
            "displaced": 0, "rebooked": 0, "no_slot": 0, "worst_delay_days": 0})
        summary["league_fixtures"] = int(
            str(summary["league_fixtures"])) + 1
        if line["status"] != "stands":
            summary["displaced"] = int(str(summary["displaced"])) + 1
        if line["status"] in ("rebooked", "no_slot"):
            displacement_key = str(line["status"])
            summary[displacement_key] = int(str(summary[displacement_key])) + 1
        summary["worst_delay_days"] = max(
            int(str(summary["worst_delay_days"])), int(str(line["delay_days"])))
    return {"league_fixtures": len(lines), "displaced": sum(1 for line in lines
                         if line["status"] != "stands"), "rebooked": sum(1 for line in lines
                        if line["status"] == "rebooked"), "no_slot": sum(1 for line in lines
                       if line["status"] == "no_slot"), "worst_delay_days": max(
            (int(str(line["delay_days"])) for line in lines), default=0),
        "divisions": [divisions[displacement_name] for displacement_name in sorted(divisions)]}


def _season_club_slots(repo: Repository, season_id: int, *,
                       as_of: str) -> tuple[list[CupFixtureSlot], dict[int, str]]:
    """Fixture slots per club across every division of a season.

    Cancelled and abandoned fixtures leave the calendar; everything
    from ``as_of`` onward counts, played or still to play, because
    congestion already suffered is part of the load being judged.
    Clubs key on the smallest team id they field in the season, so
    engine rows name one stable id per club.
    """
    season_club_fixture_rows = _season_fixture_rows(repo, season_id, as_of=as_of)
    club_ids: dict[str, int] = {}
    season_club_names: dict[int, str] = {}
    season_slots: list[CupFixtureSlot] = []
    season_seen: set[tuple[int, str, str]] = set()
    for row in season_club_fixture_rows:
        for season_side in ("home", "away"):
            season_club = str(row[f"{season_side}_club"] or row[f"{season_side}_name"])
            team_id = int(row[f"{season_side}_id"])
            club_ids[season_club] = min(club_ids.get(season_club, team_id), team_id)
            season_club_names[club_ids[season_club]] = season_club
            key = (club_ids[season_club], str(row["competition"]), str(row["scheduled_on"]))
            if key in season_seen:
                continue  # same club, competition and date: one slot
            season_seen.add(key)
            season_slots.append(CupFixtureSlot(
                slot_team_id=club_ids[season_club], slot_competition=str(row["competition"]),
                slot_on=parse_date(str(row["scheduled_on"]), field="scheduled_on")))
    return season_slots, season_club_names


def season_congestion(repo: Repository, season_id: int, *, as_of: str,
                      window_days: int = 14, max_fixtures: int = 4, min_rest_days: int = 2,
                      cup_competition: str = "Cup",
                      league_competition: str = "") -> dict[str, object]:
    """Combined-calendar congestion, rest and displacement per club.

    One board over every division of the season: busiest rolling
    window, rest violations spanning competitions, and league
    fixtures squeezed by the cup division named
    ``cup_competition``.  A season with no fixtures from ``as_of``
    refuses rather than reporting an empty board as clear.
    """
    season_slots, club_names = _season_club_slots(repo, season_id, as_of=as_of)
    if not season_slots:
        raise RefusalError("congestion_no_fixtures",
                           f"season {season_id} has no fixtures from {as_of}")
    profile = congestion_profile(season_slots, window_days=window_days, max_fixtures=max_fixtures,
                                 cup_competition=cup_competition)
    season_summaries = {row.summary_team_id: row
                 for row in rest_summaries(season_slots, min_rest_days=min_rest_days)}
    season_league_name = league_competition or next(
        (season_slot.slot_competition for season_slot in season_slots
         if season_slot.slot_competition != cup_competition), cup_competition)
    season_squeezed = {row.displacement_team_id: row for row in displacement_lines(
        season_slots, cup_competition=cup_competition, league_competition=season_league_name,
        min_gap_days=min_rest_days + 1)}
    clubs = [{
        "club": club_names[line.congested_team_id], "fixtures": line.congested_total,
        "cup_fixtures": line.congested_cup_total,
        "busiest_window_start": line.busiest_window_start.isoformat(),
        "busiest_window_count": line.busiest_window_count,
        "busiest_competitions": list(line.busiest_window_competitions),
        "windows_over_limit": line.windows_over_limit,
        "congestion_basis_points": line.congestion_basis_points, "verdict": line.congestion_verdict,
        "minimum_gap_days": season_summaries[line.congested_team_id]
        .summary_minimum_gap_days,
        "rest_violations": season_summaries[line.congested_team_id].summary_violations,
        "displaced_league_fixtures": season_squeezed[line.congested_team_id]
        .displacement_squeezed,} for line in profile]
    violations = [{
        "club": club_names[row.rest_team_id], "previous_on": row.rest_previous_on.isoformat(),
        "previous_competition": row.rest_previous_competition,
        "next_on": row.rest_next_on.isoformat(), "next_competition": row.rest_next_competition,
        "gap_days": row.rest_gap_days, "shortfall_days": row.rest_shortfall_days,
        "cross_competition": row.rest_cross_competition,
    } for row in rest_violations(season_slots, min_rest_days=min_rest_days)]
    return season_board(season_id, as_of, window_days=window_days, max_fixtures=max_fixtures,
        min_rest_days=min_rest_days,
        cup_competition=cup_competition, league_competition=season_league_name,
        rest_violation_count=len(violations), clubs=clubs, violations=violations,
        clubs_overloaded=sum(1 for club in clubs
                                    if club["verdict"] == "overloaded"))


# Cup entry/pots/groups live in cup_adapters; re-exported here so
# competition callers keep the one import home they already use.

# Movement boards live in movement_adapters; re-exported here so
# competition callers keep the one import home they already use.

__all__ = ["division_movement", "season_composition",
    "season_congestion", "season_cup_calendar",
    "season_cup_entry", "season_cup_groups",
    "season_cup_pots",]


CalendarBoard = dict[str, object]


def season_cup_calendar(repo: Repository, season_id: int, *, as_of: str,
                        cup_competition: str = "Cup", group_count: int = 4,
                        min_registered_players: int = 11,) -> CalendarBoard:
    """One readiness board for running a cup beside the league.

    Composes the congestion, entry, pots and group boards at one
    date and names the blockers an operator must clear before the
    cup can start: overloaded clubs, refused entrants, and rest
    violations across competitions.  ``ready`` is true only with
    no blockers; the component boards ride along so the verdict
    can always be traced to the rows behind it.
    """
    squad_gate = {"min_registered_players": min_registered_players}
    congestion = season_congestion(repo, season_id, as_of=as_of,
                                   cup_competition=cup_competition)  # calendar congestion
    season_entry = season_cup_entry(repo, season_id, as_of=as_of, **squad_gate)
    pots = season_cup_pots(repo, season_id, as_of=as_of, **squad_gate)
    groups = season_cup_groups(repo, season_id, as_of=as_of, group_count=group_count, **squad_gate)
    season_calendar_blockers = [f"{season_label}:{season_count}" for season_label, season_count in (
        ("clubs_overloaded", congestion["clubs_overloaded"]),
        ("rest_violations", congestion["rest_violation_count"]),
        ("entrants_refused", season_entry["refused"])) if season_count]
    return season_board(int(season_id), as_of, cup_competition=cup_competition,
        ready=not season_calendar_blockers,
        blockers=season_calendar_blockers, eligible=season_entry["eligible"],
        refused=season_entry["refused"], clubs_overloaded=congestion["clubs_overloaded"],
        rest_violation_count=congestion["rest_violation_count"], bracket_size=pots["bracket_size"],
        group_spread_basis_points=groups["spread_basis_points"], congestion=congestion,
        entry=season_entry, pots=pots, groups=groups)
