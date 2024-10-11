"""Table audit and result-impact previews over counted results.

Split from ``table_views`` at the audit seam: these views explain or
preview changes to the table (deductions, forfeits, voids, corrected
scores) rather than describing its current shape.
"""

from __future__ import annotations

from typing import Any

from seasonline.domain_standings import (
    compute_table,
    counted_results,
    deduction_totals,
    disciplinary_totals,
    division_season,
    division_teams,
    scoring_of,
    standings,
    table_cell,
)
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import CASE_TEAM_JOIN
from seasonline.timeutil import parse_date


def _forfeit_lines(counted: list, names: dict[int, str], *,
                   forfeit_home: int, forfeit_away: int,
                   scoring: Any) -> list[dict[str, object]]:
    """Forfeited counted results judged against the season score.

    Either orientation matches the configured forfeit score; a
    score matching neither names no forfeiting team and flags
    ``score_matches_config`` false, never reinterpreted.
    """
    forfeits: list[dict[str, object]] = []
    for result_row in [row for row in counted
                       if row["fixture_status"] == "forfeited"]:
        home_score, away_score = int(result_row["home_score"]), int(result_row["away_score"])
        forfeiting = (
            int(result_row["home_team_id"])
            if (home_score, away_score) == (forfeit_home, forfeit_away)
            else int(result_row["away_team_id"])
            if (home_score, away_score) == (forfeit_away, forfeit_home)
            else None)
        forfeits.append({
            "fixture_id": result_row["fixture_id"], "scheduled_on": result_row["scheduled_on"],
            "home_team": names.get(int(result_row["home_team_id"])),
            "away_team": names.get(int(result_row["away_team_id"])),
            "home_score": home_score, "away_score": away_score,
            "expected_forfeit_score": [forfeit_home, forfeit_away],
            "forfeiting_team": names.get(forfeiting) if forfeiting else None,
            "score_matches_config": forfeiting is not None,
            "home_points": (scoring.win if home_score > away_score
                            else scoring.draw if home_score == away_score
                            else scoring.loss),
            "away_points": (scoring.win if away_score > home_score
                            else scoring.draw if home_score == away_score
                            else scoring.loss)})
    return forfeits


def division_table_audit(repo: Repository, division_id: int, *, as_of: str) -> dict[str, object]:
    """Audit trail behind the table: deductions, forfeits, void results.

    Deductions list every case recorded against a division team with
    points at stake; only ``decided`` cases count toward the table, so
    an appealed deduction shows as recorded-but-not-applied until the
    appeal resolves.  Forfeits check the recorded score against the
    season forfeit score in either orientation -- a score matching
    neither is flagged, never silently reinterpreted.  Void results
    are listed as excluded; disputed results still count.  The
    recomputation proof reconciles points end to end: gross points
    awarded by counted results, minus applied deductions, must equal
    the net points standing in the table.
    """
    division, season = division_season(repo, division_id)
    table = {table_cell(row, "team_id"): row
             for row in standings(repo, division_id, as_of=as_of)}
    names = {team_id: str(row["team"]) for team_id, row in table.items()}
    case_rows = repo.store.query(
        "SELECT c.id AS case_id, c.team_id, c.offence, c.status,"
        " c.points_deducted, c.reported_on FROM discipline_cases c"
        + CASE_TEAM_JOIN + " WHERE t.division_id = ?"
        " AND c.points_deducted > 0 ORDER BY c.id", (division_id,))
    deductions: list[dict[str, object]] = []
    applied: dict[int, int] = {}
    for case in case_rows:
        team_id = int(case["team_id"])
        counts = case["status"] == "decided"
        if counts:
            applied[team_id] = applied.get(team_id, 0) + int(case["points_deducted"])
        deductions.append({
            "case_id": case["case_id"], "team_id": team_id,
            "team": names.get(team_id), "offence": case["offence"],
            "status": case["status"], "reported_on": case["reported_on"],
            "points_deducted": case["points_deducted"],
            "counts_toward_table": counts})
    reconciles = all(
        applied.get(team_id, 0) == table_cell(row, "deducted")
        for team_id, row in table.items())
    forfeit_home = int(season["forfeit_home_score"])
    forfeit_away = int(season["forfeit_away_score"])
    scoring = scoring_of(season)
    counted = counted_results(repo, division_id, as_of=as_of)
    gross_points = 0
    disputed_counted = 0
    for counted_row in counted:
        if counted_row["result_status"] == "disputed":
            disputed_counted += 1
        gross_points += (2 * scoring.draw
                         if int(counted_row["home_score"])
                         == int(counted_row["away_score"])
                         else scoring.win + scoring.loss)
    forfeits = _forfeit_lines(counted, names, forfeit_home=forfeit_home,
                              forfeit_away=forfeit_away, scoring=scoring)
    excluded = repo.store.query(
        "SELECT r.id AS result_id, f.id AS fixture_id, f.scheduled_on,"
        " r.home_score, r.away_score FROM results r"
        " JOIN fixtures f ON f.id = r.fixture_id"
        " WHERE f.division_id = ? AND r.status = 'void' ORDER BY f.id",
        (division_id,))
    net_points = sum(table_cell(row, "points") for row in table.values())
    applied_total = sum(applied.values())
    return {"deductions": deductions, "division_id": division_id,
            "division": division["name"], "as_of": as_of,
            "counted_results": len(counted),
            "disputed_results_counted": disputed_counted,
            "void_results_excluded_count": len(excluded),
            "gross_points_from_results": gross_points,
            "net_points_in_table": net_points,
            "points_reconcile": gross_points - applied_total == net_points,
            "deductions_applied_total": applied_total,
            "deductions_reconcile_with_table": reconciles,
            "forfeits": forfeits,
            "forfeit_score_mismatches": sum(
                1 for item in forfeits if not item["score_matches_config"]),
            "void_results_excluded": excluded}


def result_impact(repo: Repository, result_id: int, *, as_of: str,
                  home_score: int | None = None,
                  away_score: int | None = None,
                  void: bool = False) -> dict[str, object]:
    """Preview correcting or voiding one impacted_result: table before and after.

    Nothing is written.  The altered table recomputes from the counted
    results with this one replaced or removed, under the same scoring,
    deductions and disciplinary totals as the live table -- the proof
    that a correction or void recomputes exactly, shown before anyone
    commits to it.  Supplying both a corrected score and ``void``, or
    neither, refuses instead of guessing which preview was meant.
    """
    parse_date(as_of, field="as_of")  # before any lexical date comparison
    corrected = home_score is not None or away_score is not None
    if corrected and void:
        raise InputError("impact_conflict",
                         "choose a corrected score or void, not both")
    if not corrected and not void:
        raise InputError("impact_no_change",
                         "supply a corrected score or --void")
    if corrected and (home_score is None or away_score is None):
        raise InputError("impact_score_pair",
                         "a correction needs both home and away scores")
    if corrected and (int(home_score or 0) < 0 or int(away_score or 0) < 0):
        raise InputError("impact_score_negative", "scores cannot be negative")
    impacted_result = repo.get("result", result_id)
    if impacted_result["status"] == "void":
        raise RefusalError("result_already_void",
                           f"result {result_id} is void and not counted")
    fixture, division = repo.fixture_and_division(int(impacted_result["fixture_id"]))
    if str(fixture["scheduled_on"]) > as_of:
        raise RefusalError("impact_before_fixture",
            f"fixture is scheduled {fixture['scheduled_on']}, after {as_of}")
    division_id = int(division["id"])
    _division, season = division_season(repo, division_id)
    counted = counted_results(repo, division_id, as_of=as_of)
    altered: list[tuple[int, int, int, int]] = []
    for row in counted:
        if int(row["result_id"]) == result_id and not void:
            altered.append((int(row["home_team_id"]),
                            int(row["away_team_id"]),
                            int(home_score or 0), int(away_score or 0)))
        if int(row["result_id"]) != result_id:
            altered.append((int(row["home_team_id"]), int(row["away_team_id"]),
                            int(row["home_score"]), int(row["away_score"])))
    before = {table_cell(row, "team_id"): row
              for row in standings(repo, division_id, as_of=as_of)}
    after_lines = compute_table(
        division_teams(repo, division_id), altered,
        scoring=scoring_of(season),
        deductions=deduction_totals(repo, division_id),
        disciplinary=disciplinary_totals(repo, division_id))
    movements: list[dict[str, object]] = []
    for position, line in enumerate(after_lines, start=1):
        prior = before[line.team_id]
        movements.append({
            "team_id": line.team_id, "team": line.name,
            "position_before": prior["position"], "position_after": position,
            "movement": table_cell(prior, "position") - position,
            "points_before": prior["points"], "points_after": line.points,
            "difference_after": line.difference})
    return {"result_id": result_id, "fixture_id": fixture["id"],
            "division_id": division_id, "as_of": as_of,
            "action": "void" if void else "correct",
            "score_before": [impacted_result["home_score"], impacted_result["away_score"]],
            "score_after": None if void else [home_score, away_score],
            "movements": movements}
