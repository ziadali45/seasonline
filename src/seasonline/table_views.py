"""Computed table views: tied groups, form splits, audits, previews.

Nothing here is stored.  Every view recomputes from the counted results
and decided sanctions the live table itself reads, so a corrected or
voided result moves these views exactly as it moves the standings.
"""

from __future__ import annotations

from seasonline.domain_standings import (
    counted_results,
    division_season,
    result_tuples,
    scoring_of,
    standings,
    table_cell,
)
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
