"""Division projection adapter: standings engine over stored rows.

Split from ``engine_adapters`` at the projection seam: tariff,
aggregate and instalment adapters stay there, while the division
projection board (zones, magic numbers, schedule strength) lives
here.  ``engine_adapters`` re-exports ``division_projection``.
"""

from __future__ import annotations

from seasonline import domain_standings
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.standings_outlook import (
    magic_number,
    remaining_counts,
    strength_of_schedule,
    zone_certainty,
)
from seasonline.standings_projection import (
    PointsRange,
    ProjectionRow,
    ProjectionScoring,
    projection_table,
    rank_bounds,
    top_n_status,
)


def _zone_count(teams: list[dict[str, object]], key: str,
                zones_defined: bool) -> int | None:
    """How many teams carry a zone verdict, or None when zones are off.

    Undefined zones report null, never zero: zero would claim the zone
    exists and nobody clinched it, which the division never declared.
    """
    if not zones_defined:
        return None
    return sum(1 for team in teams if team[key])


def _projection_rows(table: list[dict[str, object]]) -> list[ProjectionRow]:
    """Engine rows from live standings rows, cell by cell."""
    cell = domain_standings.table_cell
    return [ProjectionRow(team_id=cell(row, "team_id"),
                          name=str(row["team"]),
                          points=cell(row, "points"),
                          played=cell(row, "played"),
                          difference=cell(row, "difference"),
                          scored=cell(row, "score_for"),
                          disciplinary=cell(row, "disciplinary"))
            for row in table]


def _team_projection(row: dict[str, object], rows: list[ProjectionRow],
                     counts: dict[int, int],
                     pairs: list[tuple[int, int]], *,
                     top_n: int, scoring: ProjectionScoring,
                     promotion: int, relegation: int,
                     zones_defined: bool, ranges: dict[int, PointsRange],
                     names: dict[int, str]) -> dict[str, object]:
    """One team's projection row: range, certainty, magic, run-in.

    Zone fields stay ``None`` when zones are undefined, never a
    zero or false that would read as a verdict the division
    never declared.
    """
    team_id = domain_standings.table_cell(row, "team_id")
    status = top_n_status(rows, counts, team_id, top_n, scoring)
    bounds = rank_bounds(rows, counts, team_id, scoring)
    magic = magic_number(rows, counts, team_id, top_n, scoring)
    strength = strength_of_schedule(rows, pairs, team_id)
    zone = zone_certainty(rows, counts, team_id,
                          promotion_places=promotion,
                          relegation_places=relegation,
                          scoring=scoring) if zones_defined else None
    span = ranges[team_id]
    return {
        "position": row["position"], "team_id": team_id,
        "team": row["team"], "points": row["points"],
        "played": row["played"], "remaining": counts[team_id],
        "minimum_points": span.minimum,
        "maximum_points": span.maximum,
        "best_possible_position": bounds.best_position,
        "worst_possible_position": bounds.worst_position,
        "position_locked": bounds.position_locked,
        "clinched_top_n": status.clinched,
        "eliminated_top_n": status.eliminated,
        "threats": [names[threat] for threat in status.threats],
        "guaranteed_ahead": [names[ahead]
                             for ahead in status.guaranteed_ahead],
        "magic_number": magic.points,
        "magic_achievable": magic.achievable,
        "champion_clinched": zone.champion_clinched if zone else None,
        "promotion_clinched": zone.promotion_clinched if zone else None,
        "promotion_eliminated": zone.promotion_eliminated if zone else None,
        "relegation_certain": zone.relegation_certain if zone else None,
        "relegation_avoided": zone.relegation_avoided if zone else None,
        "run_in_opponents": len(strength.opponents),
        "run_in_average_points": str(strength.average_opponent_points),
        "hardest_opponent": names.get(strength.hardest_opponent_id or -1),
        "easiest_opponent": names.get(strength.easiest_opponent_id or -1)}


def _projection_summary(teams: list[dict[str, object]], *,
                        fixtures_remaining: int,
                        zones_defined: bool) -> dict[str, object]:
    """Race roll-up so a reader need not recount the team rows.

    The title race is sealed once anyone clinched the top-N,
    leader-only when one team remains alive, complete when no
    fixtures remain and nobody clinched, and open otherwise.
    """
    clinched = [team for team in teams if team["clinched_top_n"]]
    eliminated = [team for team in teams if team["eliminated_top_n"]]
    alive = [team for team in teams
             if not team["clinched_top_n"] and not team["eliminated_top_n"]]
    locked = [team for team in teams if team["position_locked"]]
    title_race = ("sealed" if clinched else "leader_only"
                  if len(alive) == 1 else "complete"
                  if not fixtures_remaining else "open")
    return {
        "teams": len(teams),
        "clinched_top_n": len(clinched),
        "eliminated_top_n": len(eliminated),
        "alive_for_top_n": len(alive),
        "alive_teams": [team["team"] for team in alive],
        "positions_locked": len(locked),
        "locked_teams": [team["team"] for team in locked],
        "title_race": title_race,
        "magic_numbers_achievable": sum(
            1 for team in teams if team["magic_achievable"]),
        "zones_defined": zones_defined,
        **{key: _zone_count(teams, key, zones_defined) for key in (
            "promotion_clinched", "promotion_eliminated",
            "relegation_certain", "relegation_avoided")},
    }


def division_projection(repo: Repository, division_id: int, *, as_of: str,
                        top_n: int) -> dict[str, object]:
    """Points ranges, top-N certainty and magic numbers for a division.

    Remaining fixtures are the division's scheduled/confirmed/postponed
    rows; the table and scoring come from the live standings, so a
    voided result or a points deduction moves the projection exactly as
    it moves the table.  Certainty is conservative (see the engine):
    clinched means sealed under every completion, not merely likely.
    """
    table = domain_standings.standings(repo, division_id, as_of=as_of)
    if not table:
        raise RefusalError("projection_no_teams",
                           f"division {division_id} has no teams to project")
    division, season = domain_standings.division_season(repo, division_id)
    season_scoring = domain_standings.scoring_of(season)
    scoring = ProjectionScoring(win=season_scoring.win,
                                draw=season_scoring.draw,
                                loss=season_scoring.loss)
    rows = _projection_rows(table)
    pairs = [(int(row["home_team_id"]), int(row["away_team_id"]))
             for row in repo.store.query(
                 "SELECT home_team_id, away_team_id FROM fixtures"
                 " WHERE division_id = ?"
                 " AND status IN ('scheduled', 'confirmed', 'postponed')"
                 " ORDER BY scheduled_on, kickoff_at, id", (division_id,))]
    counts = dict(remaining_counts(pairs, [row.team_id for row in rows]))
    promotion = int(division["promotion_places"])
    relegation = int(division["relegation_places"])
    zones_defined = (promotion >= 1 and relegation >= 1
                     and promotion + relegation < len(rows))
    ranges = {span.team_id: span
              for span in projection_table(rows, counts, scoring)}
    names = {row.team_id: row.name for row in rows}
    teams = [_team_projection(row, rows, counts, pairs, top_n=top_n,
                              scoring=scoring, promotion=promotion,
                              relegation=relegation,
                              zones_defined=zones_defined, ranges=ranges, names=names)
             for row in table]
    return {"division_id": division_id, "as_of": as_of, "top_n": top_n,
            "promotion_places": promotion,
            "relegation_places": relegation,
            "fixtures_remaining": len(pairs),
            "summary": _projection_summary(
                teams, fixtures_remaining=len(pairs),
                zones_defined=zones_defined),
            "teams": teams}
