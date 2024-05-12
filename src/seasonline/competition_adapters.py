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

from seasonline.cup_entry import (
    CupEntrant,
    EntryField,
    bye_allocation,
    cup_entry_field,
    pot_group_draw,
    preliminary_draw,
    seeding_pots,
)
from seasonline.cup_planning import (
    CupFixtureSlot,
    congestion_profile,
    displacement_lines,
    rest_summaries,
    rest_violations,
)
from seasonline.errors import RefusalError
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_TEAMS_JOIN, FIXTURES_WITH_DIVISION
from seasonline.timeutil import parse_date


def _season_club_slots(repo: Repository, season_id: int, *,
                       as_of: str) -> tuple[list[CupFixtureSlot], dict[int, str]]:
    """Fixture slots per club across every division of a season.

    Cancelled and abandoned fixtures leave the calendar; everything
    from ``as_of`` onward counts, played or still to play, because
    congestion already suffered is part of the load being judged.
    Clubs key on the smallest team id they field in the season, so
    engine rows name one stable id per club.
    """
    repo.get("season", season_id)
    from_day = parse_date(as_of, field="as_of").isoformat()
    club_fixture_rows = repo.store.query(
        "SELECT f.scheduled_on, d.name AS competition,"
        " h.id AS home_id, h.name AS home_name, h.club_name AS home_club,"
        " a.id AS away_id, a.name AS away_name, a.club_name AS away_club"
        + FIXTURES_WITH_DIVISION + FIXTURE_TEAMS_JOIN +
        " WHERE d.season_id = ? AND f.scheduled_on >= ?"
        " AND f.status IN ('scheduled','confirmed','postponed',"
        " 'played','forfeited') ORDER BY f.scheduled_on, f.id",
        (season_id, from_day))
    club_ids: dict[str, int] = {}
    club_names: dict[int, str] = {}
    slots: list[CupFixtureSlot] = []
    seen: set[tuple[int, str, str]] = set()
    for row in club_fixture_rows:
        for side in ("home", "away"):
            club = str(row[f"{side}_club"] or row[f"{side}_name"])
            team_id = int(row[f"{side}_id"])
            club_ids[club] = min(club_ids.get(club, team_id), team_id)
            club_names[club_ids[club]] = club
            key = (club_ids[club], str(row["competition"]),
                   str(row["scheduled_on"]))
            if key in seen:
                continue  # same club, competition and date: one slot
            seen.add(key)
            slots.append(CupFixtureSlot(
                slot_team_id=club_ids[club],
                slot_competition=str(row["competition"]),
                slot_on=parse_date(str(row["scheduled_on"]),
                                   field="scheduled_on")))
    return slots, club_names


def season_congestion(repo: Repository, season_id: int, *, as_of: str,
                      window_days: int = 14, max_fixtures: int = 4,
                      min_rest_days: int = 2,
                      cup_competition: str = "Cup",
                      league_competition: str = "") -> dict[str, object]:
    """Combined-calendar congestion, rest and displacement per club.

    One board over every division of the season: busiest rolling
    window, rest violations spanning competitions, and league
    fixtures squeezed by the cup division named
    ``cup_competition``.  A season with no fixtures from ``as_of``
    refuses rather than reporting an empty board as clear.
    """
    slots, club_names = _season_club_slots(repo, season_id, as_of=as_of)
    if not slots:
        raise RefusalError("congestion_no_fixtures",
                           f"season {season_id} has no fixtures from {as_of}")
    profile = congestion_profile(slots, window_days=window_days,
                                 max_fixtures=max_fixtures,
                                 cup_competition=cup_competition)
    summaries = {row.summary_team_id: row
                 for row in rest_summaries(slots, min_rest_days=min_rest_days)}
    league_name = league_competition or next(
        (slot.slot_competition for slot in slots
         if slot.slot_competition != cup_competition), cup_competition)
    squeezed = {row.displacement_team_id: row for row in displacement_lines(
        slots, cup_competition=cup_competition, league_competition=league_name,
        min_gap_days=min_rest_days + 1)}
    clubs = [{
        "club": club_names[line.congested_team_id],
        "fixtures": line.congested_total,
        "cup_fixtures": line.congested_cup_total,
        "busiest_window_start": line.busiest_window_start.isoformat(),
        "busiest_window_count": line.busiest_window_count,
        "busiest_competitions": list(line.busiest_window_competitions),
        "windows_over_limit": line.windows_over_limit,
        "congestion_basis_points": line.congestion_basis_points,
        "verdict": line.congestion_verdict,
        "minimum_gap_days": summaries[line.congested_team_id]
        .summary_minimum_gap_days,
        "rest_violations": summaries[line.congested_team_id].summary_violations,
        "displaced_league_fixtures": squeezed[line.congested_team_id]
        .displacement_squeezed,
    } for line in profile]
    violations = [{
        "club": club_names[row.rest_team_id],
        "previous_on": row.rest_previous_on.isoformat(),
        "previous_competition": row.rest_previous_competition,
        "next_on": row.rest_next_on.isoformat(),
        "next_competition": row.rest_next_competition,
        "gap_days": row.rest_gap_days,
        "shortfall_days": row.rest_shortfall_days,
        "cross_competition": row.rest_cross_competition,
    } for row in rest_violations(slots, min_rest_days=min_rest_days)]
    return {"season_id": season_id, "as_of": as_of,
            "window_days": window_days, "max_fixtures": max_fixtures,
            "min_rest_days": min_rest_days,
            "cup_competition": cup_competition,
            "league_competition": league_name,
            "clubs_overloaded": sum(1 for club in clubs
                                    if club["verdict"] == "overloaded"),
            "rest_violation_count": len(violations),
            "clubs": clubs, "violations": violations}


def _season_entrants(repo: Repository, season_id: int, *,
                     as_of: str) -> list[CupEntrant]:
    """Every team in the season as a cup entrant, position included.

    Position is the live table position in the team's own division
    at ``as_of``; registered players are approved registrations for
    the season, counted in one grouped query for the whole season
    rather than a query per team.
    """
    from seasonline import domain_standings

    entry_season = repo.get("season", season_id)
    entry_divisions = repo.store.query(
        "SELECT id, tier FROM divisions WHERE season_id = ? ORDER BY tier, id",
        (int(entry_season["id"]),))
    if not entry_divisions:
        raise RefusalError("cup_entry_no_divisions",
                           f"season {season_id} has no divisions")
    squad_counts = {int(row["team_id"]): int(row["squad"]) for row in
                    repo.store.query(
                        "SELECT team_id, COUNT(*) AS squad FROM registrations"
                        " WHERE season_id = ? AND status = 'approved' GROUP BY team_id",
                        (season_id,))}
    team_status = {int(row["id"]): str(row["status"]) for row in repo.store.query(
        "SELECT t.id, t.status FROM teams t"
        " JOIN divisions d ON d.id = t.division_id WHERE d.season_id = ?",
        (int(entry_season["id"]),))}
    entrants: list[CupEntrant] = []
    for division in entry_divisions:
        table = domain_standings.standings(
            repo, int(division["id"]), as_of=as_of)
        for table_row in table:
            team_id = domain_standings.table_cell(table_row, "team_id")  # entrant id
            entrants.append(CupEntrant(
                entrant_team_id=team_id, entrant_name=str(table_row["team"]),
                entrant_tier=int(division["tier"]),
                entrant_position=domain_standings.table_cell(table_row, "position"),
                entrant_registered_players=squad_counts.get(team_id, 0),
                entrant_withdrawn=team_status.get(team_id) == "withdrawn"))
    return entrants


def _judged_entry_field(repo: Repository, season_id: int, *, as_of: str,
                        min_tier: int, max_tier: int,
                        min_registered_players: int) -> EntryField:
    """One home for judging a season's entrants against the gates."""
    return cup_entry_field(
        _season_entrants(repo, season_id, as_of=as_of), min_tier=min_tier,
        max_tier=max_tier, min_registered_players=min_registered_players)


def season_cup_entry(repo: Repository, season_id: int, *, as_of: str,
                     min_tier: int = 1, max_tier: int = 3,
                     min_registered_players: int = 11) -> dict[str, object]:
    """Cup entry field for a season: eligible seeds and named refusals."""
    field = _judged_entry_field(
        repo, season_id, as_of=as_of, min_tier=min_tier, max_tier=max_tier,
        min_registered_players=min_registered_players)
    return {"season_id": season_id, "as_of": as_of, "min_tier": min_tier,
            "max_tier": max_tier,
            "min_registered_players": min_registered_players,
            "eligible": field.field_eligible, "refused": field.field_refused,
            "eligible_basis_points": field.field_eligible_basis_points,
            "tiers_present": list(field.field_tiers_present),
            "teams": [{"team_id": line.entry_team_id, "team": line.entry_name,
                       "tier": line.entry_tier,
                       "eligible": line.entry_eligible,
                       "blockers": list(line.entry_blockers),
                       "seed_rank": line.entry_seed_rank}
                      for line in field.field_lines]}


PotsBoard = dict[str, object]


def season_cup_pots(repo: Repository, season_id: int, *, as_of: str,
                    pot_count: int = 4, min_tier: int = 1, max_tier: int = 3,
                    min_registered_players: int = 11) -> PotsBoard:
    """Seeding pots, byes and preliminary draw for the cup field.

    The entry field is judged first; pots and byes read only the
    eligible seeds, so a refused side can never appear in a pot by
    being named in the draw the operator prints.
    """
    pots_field = _judged_entry_field(repo, season_id, as_of=as_of,
                                     min_tier=min_tier, max_tier=max_tier,
                                     min_registered_players=min_registered_players,
                                     )
    pots = seeding_pots(pots_field, pot_count=pot_count)
    allocation = bye_allocation(pots_field)
    names = {line.entry_team_id: line.entry_name
             for line in pots_field.field_lines}
    return {"season_id": season_id, "as_of": as_of, "pot_count": pot_count,
            "eligible": pots_field.field_eligible,
            "refused": pots_field.field_refused,
            "pots": [{"pot": pot.pot_number, "teams": list(pot.pot_names),
                      "best_rank": pot.pot_best_rank,
                      "worst_rank": pot.pot_worst_rank} for pot in pots],
            "bracket_size": allocation.bye_bracket_size,
            "bye_teams": [names[team_id]
                          for team_id in allocation.bye_team_ids],
            "preliminary_ties": [{
                "tie": tie.tie_number, "home": tie.tie_home_name,
                "home_rank": tie.tie_home_rank, "away": tie.tie_away_name,
                "away_rank": tie.tie_away_rank, "rank_gap": tie.tie_rank_gap}
                for tie in preliminary_draw(pots_field)]}

# Movement boards live in movement_adapters; re-exported here so
# competition callers keep the one import home they already use.
from seasonline.movement_adapters import (  # noqa: E402
    division_movement,
    season_composition,
)

__all__ = ["division_movement", "season_composition"]


GroupsBoard = dict[str, object]


def season_cup_groups(repo: Repository, season_id: int, *, as_of: str,
                      group_count: int = 4, min_tier: int = 1, max_tier: int = 3,
                      min_registered_players: int = 11) -> GroupsBoard:
    """One-per-pot group draw for the eligible cup field.

    Groups snake across pots so rank sums stay near-equal; the
    spread between strongest and weakest group is reported in
    basis points of the mean rank sum, so an operator can see how
    balanced the draw actually is before publishing it.
    """
    groups_field = _judged_entry_field(repo, season_id, as_of=as_of,
                                       min_tier=min_tier, max_tier=max_tier,
                                       min_registered_players=min_registered_players,
                                       )
    groups = pot_group_draw(groups_field, group_count=group_count)
    rank_sums = [group.group_rank_sum for group in groups]
    mean_sum = sum(rank_sums) // len(rank_sums)
    return {"season_id": int(season_id), "as_of": as_of,
            "group_count": group_count,
            "eligible": groups_field.field_eligible,
            "refused": groups_field.field_refused,
            "rank_sum_spread": max(rank_sums) - min(rank_sums),
            "spread_basis_points": basis_points_of(
                max(rank_sums) - min(rank_sums), mean_sum),
            "groups": [{"group": group.group_number,
                        "teams": list(group.group_names),
                        "rank_sum": group.group_rank_sum}
                       for group in groups]}


CalendarBoard = dict[str, object]


def season_cup_calendar(repo: Repository, season_id: int, *, as_of: str,
                        cup_competition: str = "Cup", group_count: int = 4,
                        min_registered_players: int = 11,
                        ) -> CalendarBoard:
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
    entry = season_cup_entry(repo, season_id, as_of=as_of, **squad_gate)
    pots = season_cup_pots(repo, season_id, as_of=as_of, **squad_gate)
    groups = season_cup_groups(repo, season_id, as_of=as_of,
                               group_count=group_count, **squad_gate)
    calendar_blockers = [f"{label}:{count}" for label, count in (
        ("clubs_overloaded", congestion["clubs_overloaded"]),
        ("rest_violations", congestion["rest_violation_count"]),
        ("entrants_refused", entry["refused"])) if count]
    return {"season_id": int(season_id), "as_of": as_of,  # calendar
            "cup_competition": cup_competition,  # judged cup division
            "ready": not calendar_blockers,
            "blockers": calendar_blockers,
            "eligible": entry["eligible"], "refused": entry["refused"],
            "clubs_overloaded": congestion["clubs_overloaded"],
            "rest_violation_count": congestion["rest_violation_count"],
            "bracket_size": pots["bracket_size"],
            "group_spread_basis_points": groups["spread_basis_points"],
            "congestion": congestion, "entry": entry,
            "pots": pots, "groups": groups}
