"""Computed table views: tied groups, form splits, audits, previews.

Nothing here is stored.  Every view recomputes from the counted results
and decided sanctions the live table itself reads, so a corrected or
voided result moves these views exactly as it moves the standings.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import takewhile

from seasonline.domain_standings import (
    counted_results,
    division_season,
    result_tuples,
    scoring_of,
    standings,
    table_cell,
)
from seasonline.errors import require_input
from seasonline.repository import Repository
from seasonline.standings_outlook import MiniLine, head_to_head_order
from seasonline.standings_projection import ProjectionRow, ProjectionScoring


def _projection_scoring(repo: Repository, division_id: int) -> ProjectionScoring:
    _division, projection_season = division_season(repo, division_id)
    scoring = scoring_of(projection_season)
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
    separator_checks = (
        ("head_to_head_points", upper.points, lower.points),
        ("head_to_head_difference", upper.mini_difference, lower.mini_difference),
        ("head_to_head_scored", upper.scored, lower.scored),
        ("overall_difference", table_cell(upper_row, "difference"),
         table_cell(lower_row, "difference")),
        ("overall_scored", table_cell(upper_row, "score_for"),
         table_cell(lower_row, "score_for")),
        ("disciplinary", -table_cell(upper_row, "disciplinary"),
         -table_cell(lower_row, "disciplinary")),
    )
    for label, upper_value, lower_value in separator_checks:
        if upper_value != lower_value:
            return label
    return "team_name"


def division_tied_groups(repo: Repository, division_id: int, *, as_of: str) -> dict[str, object]:
    """Points-tied groups with their head-to-head mini-tables exposed.

    The live table already orders tied teams by this mini-league; this
    view shows the working -- mini played/won/drawn/lost, scores and
    points, plus the first key separating each adjacent pair -- so a
    secretary can answer "why are we below them?" without recomputing
    by hand.  Fixtures against teams outside the group never count.
    """
    division_division, _season = division_season(repo, division_id)
    table = standings(repo, division_id, as_of=as_of)
    division_results = result_tuples(counted_results(repo, division_id, as_of=as_of))
    scoring = _projection_scoring(repo, division_id)
    by_id = {table_cell(division_row, "team_id"): division_row for division_row in table}
    groups: list[dict[str, object]] = []
    index = 0
    while index < len(table):
        end = index
        while end < len(table) and table[end]["points"] == table[index]["points"]:
            end += 1
        members = table[index:end]
        if len(members) > 1:
            member_ids = {table_cell(division_row, "team_id") for division_row in members}
            mini = head_to_head_order(
                [_projection_row(division_row) for division_row in members],
                division_results, scoring)
            division_lines: list[dict[str, object]] = []
            for place, division_line in enumerate(mini):
                division_row = by_id[division_line.team_id]
                division_lines.append({
                    "team_id": division_line.team_id, "team": division_row["team"],
                    "table_position": division_row["position"],
                    "mini_played": division_line.played, "mini_won": division_line.won,
                    "mini_drawn": division_line.drawn, "mini_lost": division_line.lost,
                    "mini_scored": division_line.scored, "mini_conceded": division_line.conceded,
                    "mini_difference": division_line.mini_difference,
                    "mini_points": division_line.points,
                    "overall_difference": division_row["difference"],
                    "separated_from_next_by": (
                        _separator(division_line, mini[place + 1], by_id)
                        if place + 1 < len(mini) else None),})
            groups.append({
                "points": members[0]["points"],
                "teams": [division_row["team"] for division_row in members],
                "positions": [division_row["position"] for division_row in members],
                "matches_between": sum(
                    1 for division_home, division_away, _hs, _as in division_results
                    if division_home in member_ids and division_away in member_ids),
                "mini_table": division_lines,})
        index = end
    return {"tied_group_count": len(groups), "groups": groups,
            "division_id": division_id, "division": division_division["name"],
            "as_of": as_of}


def _split_line(entries: list[dict[str, object]], scoring: ProjectionScoring,
                label: str) -> dict[str, object]:
    """One form split (home, away, window) from ordered result entries."""
    wins = sum(1 for split_entry in entries if split_entry["letter"] == "W")
    draws = sum(1 for split_entry in entries if split_entry["letter"] == "D")
    losses = len(entries) - wins - draws
    scored = sum(table_cell(split_entry, "scored") for split_entry in entries)
    conceded = sum(table_cell(split_entry, "conceded") for split_entry in entries)
    return {"split": label, "played": len(entries), "won": wins, "drawn": draws,
            "lost": losses,
            "points": wins * scoring.win + draws * scoring.draw
            + losses * scoring.loss,
            "scored": scored, "conceded": conceded,
            "difference": scored - conceded,
            "clean_sheets": sum(1 for split_entry in entries if split_entry["conceded"] == 0),
            "failed_to_score": sum(1 for split_entry in entries if split_entry["scored"] == 0),
            "form": "".join(str(split_entry["letter"]) for split_entry in entries)}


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
        current_length = sum(1 for _ in takewhile(
            lambda letter: letter == last, reversed(letters)))
    unbeaten = sum(1 for _ in takewhile(
        lambda letter: letter != "L", reversed(letters)))
    winless = sum(1 for _ in takewhile(
        lambda letter: letter != "W", reversed(letters)))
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
    require_input(1 <= window <= 60, "form_window_range",
                  f"window {window} must be between 1 and 60")
    team_team, team_division, _season = repo.team_context(team_id)
    division_id = int(team_division["id"])
    scoring = _projection_scoring(repo, division_id)
    team_entries: list[dict[str, object]] = []
    for result_row in [team_row for team_row in counted_results(
            repo, division_id, as_of=as_of)
            if team_id in (int(team_row["home_team_id"]),
                           int(team_row["away_team_id"]))]:
        home_id, away_id = int(result_row["home_team_id"]), int(result_row["away_team_id"])
        at_home = home_id == team_id
        scored = int(result_row["home_score"] if at_home else result_row["away_score"])
        conceded = int(result_row["away_score"] if at_home else result_row["home_score"])
        team_entries.append({
            "fixture_id": result_row["fixture_id"], "scheduled_on": result_row["scheduled_on"],
            "venue": "home" if at_home else "away",
            "opponent_id": away_id if at_home else home_id,
            "scored": scored, "conceded": conceded,
            "letter": "W" if scored > conceded else "L" if scored < conceded else "D",})
    letters = [str(team_entry["letter"]) for team_entry in team_entries]
    return {"team_id": team_id, "team": team_team["name"], "division_id": division_id,
            "as_of": as_of, "window": window,
            "splits": [
                _split_line(team_entries, scoring, "all"),
                _split_line([e for e in team_entries if e["venue"] == "home"],
                            scoring, "home"),
                _split_line([e for e in team_entries if e["venue"] == "away"],
                            scoring, "away"),
                _split_line(team_entries[-window:], scoring, f"last_{window}"),
            ],
            "streaks": _streaks(letters), "results": team_entries}


