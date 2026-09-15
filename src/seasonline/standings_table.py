"""Pure standings table computation with the full tiebreak chain.

Split from ``domain_standings`` at the computation seam: stored
result gathering, deductions and views stay there, while the
table as a pure function of results, scoring and deductions
lives here.  ``domain_standings`` re-exports the public names.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

from seasonline.errors import RefusalError
from seasonline.store import Row


@dataclass
class TeamLine:
    team_id: int
    name: str  # team line name
    played: int = 0
    won: int = 0
    drawn: int = 0
    lost: int = 0
    score_for: int = 0
    score_against: int = 0
    points: int = 0
    deducted: int = 0
    disciplinary: int = 0
    form: list[str] = field(default_factory=list)

    @property
    def difference(self) -> int:
        return self.score_for - self.score_against

    def as_row(self, position: int, zone: str) -> dict[str, object]:
        return {"position": position, "team_id": self.team_id,
            "team": self.name, "played": self.played,
            "won": self.won, "drawn": self.drawn,
            "lost": self.lost, "score_for": self.score_for,
            "score_against": self.score_against, "difference": self.difference,
            "points": self.points, "deducted": self.deducted,
            "disciplinary": self.disciplinary, "form": "".join(self.form[-5:]),
            "zone": zone,}


class Scoring(NamedTuple):
    win: int = 3
    draw: int = 1
    loss: int = 0


DEFAULT_SCORING = Scoring()


def scoring_of(season: Row) -> Scoring:
    """Season scoring rules as the value object ``compute_table`` consumes."""
    return Scoring(win=int(season["points_win"]), draw=int(season["points_draw"]),
                   loss=int(season["points_loss"]))


def compute_table(teams: list[tuple[int, str]],
    results: list[tuple[int, int, int, int]], *,
    scoring: Scoring = DEFAULT_SCORING, deductions: dict[int, int] | None = None,
    disciplinary: dict[int, int] | None = None,) -> list[TeamLine]:
    """Build the ordered table.

    ``results`` are (home_id, away_id, home_score, away_score) in played
    order (form depends on it).  Results naming unknown teams are ignored
    only if both teams are unknown to the division; a half-known result is
    a data error the caller must surface, so it raises.
    """
    lines = {team_id: TeamLine(team_id=team_id, name=name) for team_id, name in teams}
    for home_id, away_id, home_score, away_score in results:
        if home_id not in lines or away_id not in lines:
            raise RefusalError("standings_team_outside_division",
                f"result names team outside division: {home_id} v {away_id}",)
        home, away = lines[home_id], lines[away_id]
        home.played += 1
        away.played += 1
        home.score_for += home_score
        home.score_against += away_score
        away.score_for += away_score
        away.score_against += home_score
        if home_score > away_score:
            home.won += 1
            away.lost += 1
            home.points += scoring.win
            away.points += scoring.loss
            home.form.append("W")
            away.form.append("L")
        elif home_score < away_score:
            away.won += 1
            home.lost += 1
            away.points += scoring.win
            home.points += scoring.loss
            home.form.append("L")
            away.form.append("W")
        if home_score == away_score:
            home.drawn += 1
            away.drawn += 1
            home.points += scoring.draw
            away.points += scoring.draw
            home.form.append("D")
            away.form.append("D")
    for team_id, amount in (deductions or {}).items():
        if team_id in lines:
            lines[team_id].points -= amount
            lines[team_id].deducted += amount
    for team_id, amount in (disciplinary or {}).items():
        if team_id in lines:
            lines[team_id].disciplinary += amount
    ordered = sorted(lines.values(), key=lambda line: -line.points)
    # Resolve each points-tied group with the head-to-head mini-league.
    resolved: list[TeamLine] = []
    index = 0
    while index < len(ordered):
        end = index
        while end < len(ordered) and ordered[end].points == ordered[index].points:
            end += 1
        group = ordered[index:end]
        if len(group) > 1:
            group = _break_tie(group, results, scoring)
        resolved.extend(group)
        index = end
    return resolved


def _break_tie(group: list[TeamLine],
    results: list[tuple[int, int, int, int]], scoring: Scoring,) -> list[TeamLine]:
    ids = {line.team_id for line in group}
    mini_points = dict.fromkeys(ids, 0)
    mini_diff = dict.fromkeys(ids, 0)
    mini_scored = dict.fromkeys(ids, 0)
    for home_id, away_id, home_score, away_score in [result for result in results
            if result[0] in ids and result[1] in ids]:
        mini_diff[home_id] += home_score - away_score
        mini_diff[away_id] += away_score - home_score
        mini_scored[home_id] += home_score
        mini_scored[away_id] += away_score
        if home_score > away_score:
            mini_points[home_id] += scoring.win
            mini_points[away_id] += scoring.loss
        elif home_score < away_score:
            mini_points[away_id] += scoring.win
            mini_points[home_id] += scoring.loss
        if home_score - away_score == 0:
            mini_points[home_id] += scoring.draw
            mini_points[away_id] += scoring.draw
    return sorted(group,
        # Same key as standings_form.head_to_head_order: mini points,
        # mini difference, mini scored, overall difference/scored,
        # disciplinary, name, id -- one ordering, two projections.
        key=lambda line: (-mini_points[line.team_id],
            -mini_diff[line.team_id], -mini_scored[line.team_id],
            -line.difference, -line.score_for, line.disciplinary,
            line.name, line.team_id),
    )
