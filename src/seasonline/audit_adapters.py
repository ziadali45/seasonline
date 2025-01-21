"""Live audit adapters: pure audit engines over stored rows.

These reports exist to catch drift the write paths should have
prevented -- a roster approved before an age band tightened, a shirt
clash introduced by import -- so they read approved rows as stored
and report breaches as data.  Nothing here repairs; reconciliation
and the domain verbs own writes.
"""

from __future__ import annotations

from seasonline.eligibility_rules import (
    AgeBand,
    RosterPlayer,
    RosterRules,
    audit_roster,
    check_age_band,
)
from seasonline.repository import Repository
from seasonline.scheduling_audit import (
    fairness_audit,
    kickoff_spacing_violations,
)
from seasonline.scheduling_plan import FixtureCandidate
from seasonline.sql_shapes import REGISTRATION_PLAYER_JOIN
from seasonline.store import Row
from seasonline.timeutil import minutes_of, parse_date, parse_time


def team_roster_audit(repo: Repository, team_id: int, *, min_goalkeepers: int = 1,
                      playing_up_years: int = 0) -> dict[str, object]:
    """Audit one team's approved roster for its division's season.

    Size limits come from the division (``roster_min``/``roster_max``);
    a division allowing more than sixty exceeds the published audit
    rules and refuses in the engine rather than being silently capped.
    Shirt numbers prefer the registration's, falling back to the
    player's, then zero -- which the audit flags out of range instead
    of inventing a number.  Age verdicts need both division bounds;
    with either missing the squad is reported ``unbanded`` and no age
    judgement is made.  ``ok`` requires a clean composition audit and,
    when banded, every player age-eligible at season start.
    """
    team, team_division, season = repo.team_context(team_id)
    team_roster_rows = repo.store.query("SELECT p.id AS player_id, p.full_name, p.date_of_birth,"
        " p.position, COALESCE(r.shirt_number, p.shirt_number, 0)"
        "   AS shirt_number" + REGISTRATION_PLAYER_JOIN +
        " WHERE r.team_id = ? AND r.season_id = ?"
        " AND r.status = 'approved' ORDER BY p.full_name, p.id", (team_id, int(season["id"])))
    team_min_age, team_max_age = team_division["min_age"], team_division["max_age"]
    team_band = None
    if team_min_age is not None and team_max_age is not None:
        team_band = AgeBand(int(team_min_age), int(team_max_age))
    team_roster_season_start = parse_date(str(season["starts_on"]), field="starts_on")
    players: list[dict[str, object]] = []
    team_roster: list[RosterPlayer] = []
    team_age_issues: list[str] = []
    for roster_row in team_roster_rows:
        team_verdict = None
        team_category = "unbanded"
        if team_band is not None:
            team_verdict = check_age_band(
                parse_date(str(roster_row["date_of_birth"]), field="date_of_birth"),
                team_band, team_roster_season_start, playing_up_years)
            team_category = team_verdict.category
            if not team_verdict.eligible:
                team_age_issues.append(
                    f"age_ineligible:{roster_row['player_id']}:{team_category}")
        team_roster.append(RosterPlayer(
            player_id=str(roster_row["player_id"]), position=str(roster_row["position"] or ""),
            shirt_number=int(roster_row["shirt_number"]), age_group=team_category))
        players.append({
            "player_id": int(roster_row["player_id"]),
            "player": roster_row["full_name"], "position": roster_row["position"],
            "shirt_number": int(roster_row["shirt_number"]),
            "age_at_season_start": None if team_verdict is None
            else team_verdict.age_at_start, "age_category": team_category,
            "age_eligible": None if team_verdict is None else team_verdict.eligible})
    team_audit = audit_roster(tuple(team_roster), RosterRules(
        min_size=int(team_division["roster_min"]), max_size=int(team_division["roster_max"]),
        min_goalkeepers=min_goalkeepers, shirt_min=1, shirt_max=99))
    team_issues = [*team_audit.issues, *team_age_issues]
    return {"team_id": team_id, "team": team["name"], "division_id": int(team_division["id"]),
            "season_id": int(season["id"]), "age_band": None if team_band is None else {
                "min_age": team_band.min_age, "max_age": team_band.max_age},
            "size": team_audit.size, "goalkeepers": team_audit.goalkeepers,
            "ok": not team_issues, "issues": team_issues,
            "group_counts": [list(pair) for pair in team_audit.group_counts], "players": players}


def _calendar_slices(
        fixture_rows: list[Row], occupancy: int
) -> tuple[dict[int, list[tuple[int, int]]], list[FixtureCandidate], list[str], bool]:
    """Rounds, spacing candidates and structural issues from fixtures.

    Drift the fairness engine would refuse -- a team twice in
    one round, a self-match, a fixture overrunning its day --
    is reported as an issue and the affected slice skipped, so
    one bad imported row cannot hide the rest of the audit.
    The duplicate flag rides along because fairness is only
    judged on rounds where every team appears at most once.
    """
    rounds: dict[int, list[tuple[int, int]]] = {}
    calendar_candidates: list[FixtureCandidate] = []
    calendar_issues: list[str] = []
    for fixture_row in fixture_rows:
        fixture_id = int(fixture_row["id"])
        home = int(fixture_row["home_team_id"])
        calendar_away = int(fixture_row["away_team_id"])
        calendar_kickoff = minutes_of(parse_time(str(fixture_row["kickoff_at"])))
        if home == calendar_away:
            calendar_issues.append(f"self_fixture:{fixture_id}")
            continue
        rounds.setdefault(int(fixture_row["round_number"]), []).append((home, calendar_away))
        if calendar_kickoff + occupancy > 1440:
            calendar_issues.append(f"fixture_overruns_day:{fixture_id}")
            continue
        calendar_candidates.append(FixtureCandidate(
            fixture_id=fixture_id, home_team_id=home, away_team_id=calendar_away,
            venue_id=None if fixture_row["venue_id"] is None
            else int(fixture_row["venue_id"]), pitch=int(fixture_row["pitch"]),
            day=parse_date(str(fixture_row["scheduled_on"]), field="scheduled_on"),
            kickoff_minutes=calendar_kickoff, duration_minutes=occupancy,
            round_no=int(fixture_row["round_number"])))
    calendar_duplicate = False
    for calendar_round_number in sorted(rounds):
        calendar_seen: set[int] = set()
        for home, calendar_away in rounds[calendar_round_number]:
            for calendar_team_id in (home, calendar_away):
                if calendar_team_id in calendar_seen:
                    calendar_issues.append(
                        f"duplicate_team_in_round:{calendar_round_number}:{calendar_team_id}")
                    calendar_duplicate = True
                calendar_seen.add(calendar_team_id)
    if not fixture_rows:
        calendar_issues.append("no_fixtures")
    return rounds, calendar_candidates, calendar_issues, calendar_duplicate


def _fairness_block(rounds: dict[int, list[tuple[int, int]]], home_venues: dict[int, int],
                    names: dict[int, str]) -> dict[str, object]:
    """Fairness audit as data; breaks are reported, not issues.

    Some calendars legitimately trade home/away breaks for
    venue shares, so the block names them without failing the
    audit the way structural drift does.
    """
    audit = fairness_audit(
        [rounds[number] for number in sorted(rounds)], home_venues or None)
    return {
        "total_breaks": audit.total_breaks, "max_streak": audit.max_streak,
        "teams": [{"team_id": team.team_id, "team": names.get(team.team_id),
                   "home_count": team.home_count, "away_count": team.away_count,
                   "longest_home_streak": team.longest_home_streak,
                   "longest_away_streak": team.longest_away_streak,
                   "breaks": team.breaks} for team in audit.teams],
        "rounds": [{"round_number": number, "fixture_count": fairness_round_audit.fixture_count,
                    "venue_clashes": fairness_round_audit.venue_clashes,
                    "home_team_ids": list(fairness_round_audit.home_team_ids)}
                   for number, fairness_round_audit in zip(
                       sorted(rounds), audit.rounds, strict=True)]}


def division_calendar_audit(repo: Repository, division_id: int, *,
                            min_gap_minutes: int | None = None
                            ) -> dict[str, object]:
    """Audit a division calendar for fairness and pitch spacing.

    Cancelled and abandoned fixtures are excluded; every other
    status still occupies its round and pitch.  The spacing
    gap defaults to the division turnaround.
    """
    division_division, _season = repo.division_and_season(division_id)
    division_gap = (int(division_division["turnaround_minutes"]) if min_gap_minutes is None
           else min_gap_minutes)
    division_fixture_rows = repo.store.query(
        "SELECT * FROM fixtures WHERE division_id = ?"
        " AND status NOT IN ('cancelled', 'abandoned')"
        " ORDER BY round_number, scheduled_on, kickoff_at, id", (division_id,))
    division_names = {int(row["id"]): str(row["name"]) for row in repo.store.query(
        "SELECT id, name FROM teams WHERE division_id = ?", (division_id,))}
    division_home_venues = {int(row["id"]): int(row["home_venue_id"])
                   for row in repo.store.query(
                       "SELECT id, home_venue_id FROM teams"
                       " WHERE division_id = ?"
                       " AND home_venue_id IS NOT NULL", (division_id,))}
    division_occupancy = (int(division_division["match_minutes"])
                 + int(division_division["turnaround_minutes"]))
    rounds, division_candidates, issues, division_duplicate = _calendar_slices(
        division_fixture_rows, division_occupancy)
    fairness = (_fairness_block(rounds, division_home_venues, division_names)
                if rounds and not division_duplicate else None)
    division_violations = kickoff_spacing_violations(division_candidates, division_gap)
    return {"fixture_count": len(division_fixture_rows), "division_id": division_id,
            "division": division_division["name"], "round_numbers": sorted(rounds),
            "ok": not issues and not division_violations, "issues": issues, "fairness": fairness,
            "spacing": {"min_gap_minutes": division_gap, "violations": [{
                            "venue_id": division_breach.venue_id, "pitch": division_breach.pitch,
                            "day": division_breach.day.isoformat(),
                            "first_fixture_id": division_breach.first_fixture_id,
                            "second_fixture_id": division_breach.second_fixture_id,
                            "gap_minutes": division_breach.gap_minutes,
                            "required_minutes": division_breach.required_minutes}
                            for division_breach in division_violations]}}
