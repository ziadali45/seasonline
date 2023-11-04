"""Computed table views: tied groups, form splits, audits, previews.

Nothing here is stored.  Every view recomputes from the counted results
and decided sanctions the live table itself reads, so a corrected or
voided result moves these views exactly as it moves the standings.
"""

from __future__ import annotations

from collections.abc import Callable

from seasonline.domain_standings import (
    compute_table,
    counted_results,
    deduction_totals,
    disciplinary_totals,
    division_season,
    division_teams,
    result_tuples,
    scoring_of,
    standings,
    table_cell,
)
from seasonline.errors import InputError, RefusalError, require_input
from seasonline.repository import Repository
from seasonline.standings_outlook import MiniLine, head_to_head_order
from seasonline.standings_projection import ProjectionRow, ProjectionScoring
from seasonline.timeutil import parse_date


def _projection_scoring(repo: Repository, division_id: int) -> ProjectionScoring:
    _division, season = division_season(repo, division_id)
    scoring = scoring_of(season)
    return ProjectionScoring(win=scoring.win, draw=scoring.draw, loss=scoring.loss)


def _projection_row(row: dict[str, object]) -> ProjectionRow:
    return ProjectionRow(
        team_id=table_cell(row, "team_id"), name=str(row["team"]),
        points=table_cell(row, "points"), played=table_cell(row, "played"),
        difference=table_cell(row, "difference"),
        scored=table_cell(row, "score_for"),
        disciplinary=table_cell(row, "disciplinary"))


def _separator(upper: MiniLine, lower: MiniLine,
               table: dict[int, dict[str, object]]) -> str:
    """First tiebreak key separating two adjacent mini-table lines."""
    upper_row, lower_row = table[upper.team_id], table[lower.team_id]
    checks = (
        ("head_to_head_points", upper.points, lower.points),
        ("head_to_head_difference", upper.difference, lower.difference),
        ("head_to_head_scored", upper.scored, lower.scored),
        ("overall_difference", table_cell(upper_row, "difference"),
         table_cell(lower_row, "difference")),
        ("overall_scored", table_cell(upper_row, "score_for"),
         table_cell(lower_row, "score_for")),
        ("disciplinary", -table_cell(upper_row, "disciplinary"),
         -table_cell(lower_row, "disciplinary")),
    )
    for label, upper_value, lower_value in checks:
        if upper_value != lower_value:
            return label
    return "team_name"


def division_tied_groups(repo: Repository, division_id: int, *,
                         as_of: str) -> dict[str, object]:
    """Points-tied groups with their head-to-head mini-tables exposed.

    The live table already orders tied teams by this mini-league; this
    view shows the working -- mini played/won/drawn/lost, scores and
    points, plus the first key separating each adjacent pair -- so a
    secretary can answer "why are we below them?" without recomputing
    by hand.  Fixtures against teams outside the group never count.
    """
    parse_date(as_of, field="as_of")
    division, _season = division_season(repo, division_id)
    table = standings(repo, division_id, as_of=as_of)
    results = result_tuples(counted_results(repo, division_id, as_of=as_of))
    scoring = _projection_scoring(repo, division_id)
    by_id = {table_cell(row, "team_id"): row for row in table}
    groups: list[dict[str, object]] = []
    index = 0
    while index < len(table):
        end = index
        while end < len(table) and table[end]["points"] == table[index]["points"]:
            end += 1
        members = table[index:end]
        if len(members) > 1:
            member_ids = {table_cell(row, "team_id") for row in members}
            mini = head_to_head_order(
                [_projection_row(row) for row in members], results, scoring)
            lines: list[dict[str, object]] = []
            for place, line in enumerate(mini):
                row = by_id[line.team_id]
                lines.append({
                    "team_id": line.team_id, "team": row["team"],
                    "table_position": row["position"],
                    "mini_played": line.played, "mini_won": line.won,
                    "mini_drawn": line.drawn, "mini_lost": line.lost,
                    "mini_scored": line.scored, "mini_conceded": line.conceded,
                    "mini_difference": line.difference,
                    "mini_points": line.points,
                    "overall_difference": row["difference"],
                    "separated_from_next_by": (
                        _separator(line, mini[place + 1], by_id)
                        if place + 1 < len(mini) else None),
                })
            groups.append({
                "points": members[0]["points"],
                "teams": [row["team"] for row in members],
                "positions": [row["position"] for row in members],
                "matches_between": sum(
                    1 for home, away, _hs, _as in results
                    if home in member_ids and away in member_ids),
                "mini_table": lines,
            })
        index = end
    return {"division_id": division_id, "division": division["name"],
            "as_of": as_of, "tied_group_count": len(groups), "groups": groups}


def _split_line(entries: list[dict[str, object]], scoring: ProjectionScoring,
                label: str) -> dict[str, object]:
    """One form split (home, away, window) from ordered result entries."""
    wins = sum(1 for entry in entries if entry["letter"] == "W")
    draws = sum(1 for entry in entries if entry["letter"] == "D")
    losses = len(entries) - wins - draws
    scored = sum(table_cell(entry, "scored") for entry in entries)
    conceded = sum(table_cell(entry, "conceded") for entry in entries)
    return {"split": label, "played": len(entries), "won": wins, "drawn": draws,
            "lost": losses,
            "points": wins * scoring.win + draws * scoring.draw
            + losses * scoring.loss,
            "scored": scored, "conceded": conceded,
            "difference": scored - conceded,
            "clean_sheets": sum(1 for entry in entries if entry["conceded"] == 0),
            "failed_to_score": sum(1 for entry in entries if entry["scored"] == 0),
            "form": "".join(str(entry["letter"]) for entry in entries)}


def _streaks(letters: list[str]) -> dict[str, object]:
    """Current and longest winning/unbeaten/winless runs, exact counts."""
    def longest(predicate: Callable[[str], bool]) -> int:
        best = run = 0
        for letter in letters:
            run = run + 1 if predicate(letter) else 0
            best = max(best, run)
        return best

    current_kind = "none"
    current_length = 0
    if letters:
        last = letters[-1]
        current_kind = {"W": "winning", "D": "drawing", "L": "losing"}[last]
        for letter in reversed(letters):
            if letter != last:
                break
            current_length += 1
    unbeaten = 0
    for letter in reversed(letters):
        if letter == "L":
            break
        unbeaten += 1
    winless = 0
    for letter in reversed(letters):
        if letter == "W":
            break
        winless += 1
    return {"current_kind": current_kind, "current_length": current_length,
            "current_unbeaten": unbeaten, "current_winless": winless,
            "longest_winning": longest(lambda letter: letter == "W"),
            "longest_unbeaten": longest(lambda letter: letter != "L"),
            "longest_winless": longest(lambda letter: letter != "W")}


def team_form_splits(repo: Repository, team_id: int, *, as_of: str,
                     window: int = 5) -> dict[str, object]:
    """Home/away/last-N form splits and streaks for one team at ``as_of``.

    Splits are computed views over the same counted results as the
    table -- never stored -- with points under the season scoring.
    The window covers the most recent ``window`` results (fewer when
    the team has played fewer); a non-positive window refuses rather
    than reading as "all results".
    """
    parse_date(as_of, field="as_of")
    require_input(1 <= window <= 60, "form_window_range",
                  f"window {window} must be between 1 and 60")
    team, division, _season = repo.team_context(team_id)
    division_id = int(division["id"])
    scoring = _projection_scoring(repo, division_id)
    entries: list[dict[str, object]] = []
    for row in counted_results(repo, division_id, as_of=as_of):
        home_id, away_id = int(row["home_team_id"]), int(row["away_team_id"])
        if team_id not in (home_id, away_id):
            continue
        at_home = home_id == team_id
        scored = int(row["home_score"] if at_home else row["away_score"])
        conceded = int(row["away_score"] if at_home else row["home_score"])
        entries.append({
            "fixture_id": row["fixture_id"], "scheduled_on": row["scheduled_on"],
            "venue": "home" if at_home else "away",
            "opponent_id": away_id if at_home else home_id,
            "scored": scored, "conceded": conceded,
            "letter": "W" if scored > conceded else "L" if scored < conceded else "D",
        })
    letters = [str(entry["letter"]) for entry in entries]
    return {"team_id": team_id, "team": team["name"], "division_id": division_id,
            "as_of": as_of, "window": window,
            "splits": [
                _split_line(entries, scoring, "all"),
                _split_line([e for e in entries if e["venue"] == "home"],
                            scoring, "home"),
                _split_line([e for e in entries if e["venue"] == "away"],
                            scoring, "away"),
                _split_line(entries[-window:], scoring, f"last_{window}"),
            ],
            "streaks": _streaks(letters), "results": entries}


def division_table_audit(repo: Repository, division_id: int, *,
                         as_of: str) -> dict[str, object]:
    """Audit trail behind the table: deductions, forfeits, void results.

    Deductions list every case recorded against a division team with
    points at stake; only ``decided`` cases count toward the table, so
    an appealed deduction shows as recorded-but-not-applied until the
    appeal resolves.  Forfeits check the recorded score against the
    season forfeit score in either orientation -- a score matching
    neither is flagged, never silently reinterpreted.  Void results
    are listed as excluded; disputed results still count.
    """
    parse_date(as_of, field="as_of")
    division, season = division_season(repo, division_id)
    table = {table_cell(row, "team_id"): row
             for row in standings(repo, division_id, as_of=as_of)}
    names = {team_id: str(row["team"]) for team_id, row in table.items()}
    case_rows = repo.store.query(
        "SELECT c.id AS case_id, c.team_id, c.offence, c.status,"
        " c.points_deducted, c.reported_on FROM discipline_cases c"
        " JOIN teams t ON t.id = c.team_id WHERE t.division_id = ?"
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
    forfeits: list[dict[str, object]] = []
    for row in counted_results(repo, division_id, as_of=as_of):
        if row["fixture_status"] != "forfeited":
            continue
        home_score, away_score = int(row["home_score"]), int(row["away_score"])
        if (home_score, away_score) == (forfeit_home, forfeit_away):
            forfeiting = int(row["home_team_id"])
        elif (home_score, away_score) == (forfeit_away, forfeit_home):
            forfeiting = int(row["away_team_id"])
        else:
            forfeiting = None
        forfeits.append({
            "fixture_id": row["fixture_id"], "scheduled_on": row["scheduled_on"],
            "home_team": names.get(int(row["home_team_id"])),
            "away_team": names.get(int(row["away_team_id"])),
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
    excluded = repo.store.query(
        "SELECT r.id AS result_id, f.id AS fixture_id, f.scheduled_on,"
        " r.home_score, r.away_score FROM results r"
        " JOIN fixtures f ON f.id = r.fixture_id"
        " WHERE f.division_id = ? AND r.status = 'void' ORDER BY f.id",
        (division_id,))
    return {"division_id": division_id, "division": division["name"],
            "as_of": as_of, "deductions": deductions,
            "deductions_applied_total": sum(applied.values()),
            "deductions_reconcile_with_table": reconciles,
            "forfeits": forfeits,
            "forfeit_score_mismatches": sum(
                1 for item in forfeits if not item["score_matches_config"]),
            "void_results_excluded": excluded}


def result_impact(repo: Repository, result_id: int, *, as_of: str,
                  home_score: int | None = None,
                  away_score: int | None = None,
                  void: bool = False) -> dict[str, object]:
    """Preview correcting or voiding one result: table before and after.

    Nothing is written.  The altered table recomputes from the counted
    results with this one replaced or removed, under the same scoring,
    deductions and disciplinary totals as the live table -- the proof
    that a correction or void recomputes exactly, shown before anyone
    commits to it.  Supplying both a corrected score and ``void``, or
    neither, refuses instead of guessing which preview was meant.
    """
    parse_date(as_of, field="as_of")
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
    result = repo.get("result", result_id)
    if result["status"] == "void":
        raise RefusalError("result_already_void",
                           f"result {result_id} is void and not counted")
    fixture, division = repo.fixture_and_division(int(result["fixture_id"]))
    if str(fixture["scheduled_on"]) > as_of:
        raise RefusalError(
            "impact_before_fixture",
            f"fixture is scheduled {fixture['scheduled_on']}, after {as_of}")
    division_id = int(division["id"])
    _division, season = division_season(repo, division_id)
    counted = counted_results(repo, division_id, as_of=as_of)
    altered: list[tuple[int, int, int, int]] = []
    for row in counted:
        if int(row["result_id"]) == result_id:
            if not void:
                altered.append((int(row["home_team_id"]),
                                int(row["away_team_id"]),
                                int(home_score or 0), int(away_score or 0)))
            continue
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
            "score_before": [result["home_score"], result["away_score"]],
            "score_after": None if void else [home_score, away_score],
            "movements": movements}
