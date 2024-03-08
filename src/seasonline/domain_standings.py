"""Standings computation with a full tiebreak chain.

The table is a pure function of played results, points deductions and the
season scoring rules -- nothing is stored, so a corrected or voided result
recomputes the table exactly.  Tiebreak order: points, head-to-head points
among tied teams, head-to-head score difference, overall score difference,
scores for, disciplinary points (fewer is better), then team name for a
stable deterministic order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    CARD_POINTS_CASE,
    CASE_TEAM_JOIN,
    EVENT_FIXTURE_JOIN,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date


@dataclass
class TeamLine:
    team_id: int
    name: str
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
        return { "position": position,
            "team_id": self.team_id,
            "team": self.name,
            "played": self.played,
            "won": self.won,
            "drawn": self.drawn,
            "lost": self.lost,
            "score_for": self.score_for,
            "score_against": self.score_against,
            "difference": self.difference,
            "points": self.points,
            "deducted": self.deducted,
            "disciplinary": self.disciplinary,
            "form": "".join(self.form[-5:]),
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


def division_season(repo: Repository, division_id: int) -> tuple[Row, Row]:
    """Division plus its season: the pair every table view reasons over."""
    return repo.division_and_season(division_id)


def counted_results(repo: Repository, division_id: int, *,
                    as_of: str) -> list[Row]:
    """Results the table counts at ``as_of``, in played order.

    One home for the counted-result definition -- non-void results on
    fixtures scheduled on or before ``as_of`` (disputed results count
    until voided) -- so standings, form and audit views cannot drift
    apart on which results exist.  Fixture/result statuses ride along
    for views that explain forfeits or corrections.
    """
    counted_through = parse_date(as_of, field="as_of").isoformat()
    return repo.store.query("SELECT f.id AS fixture_id, f.scheduled_on, f.home_team_id,"
        " f.away_team_id, f.status AS fixture_status, r.id AS result_id,"
        " r.home_score, r.away_score, r.status AS result_status"
        " FROM results r JOIN fixtures f ON f.id = r.fixture_id"
        " WHERE f.division_id = ? AND r.status != 'void'"
        " AND f.scheduled_on <= ? ORDER BY f.scheduled_on, f.kickoff_at, f.id",
        (division_id, counted_through))


def result_tuples(rows: list[Row]) -> list[tuple[int, int, int, int]]:
    """Counted-result rows as the (home, away, home score, away score)
    tuples ``compute_table`` and the head-to-head engine consume."""
    return [(int(row["home_team_id"]), int(row["away_team_id"]),
             int(row["home_score"]), int(row["away_score"])) for row in rows]


def table_cell(row: dict[str, object], key: str) -> int:
    """Integer cell of a standings row, refusing a malformed table.

    Booleans are refused explicitly: ``True`` is an ``int`` in Python
    but never a points total, and silently reading it as one would
    fabricate a table.
    """
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise RefusalError("standings_row_type",
                           f"standings {key} is not an integer: {value!r}")
    return value


def compute_table(
    teams: list[tuple[int, str]],
    results: list[tuple[int, int, int, int]],
    *,
    scoring: Scoring = DEFAULT_SCORING,
    deductions: dict[int, int] | None = None,
    disciplinary: dict[int, int] | None = None, ) -> list[TeamLine]:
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
                f"result names team outside division: {home_id} v {away_id}",
            )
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


def _break_tie(
    group: list[TeamLine],
    results: list[tuple[int, int, int, int]],
    scoring: Scoring, ) -> list[TeamLine]:
    ids = {line.team_id for line in group}
    mini_points = dict.fromkeys(ids, 0)
    mini_diff = dict.fromkeys(ids, 0)
    for home_id, away_id, home_score, away_score in [
            result for result in results
            if result[0] in ids and result[1] in ids]:
        mini_diff[home_id] += home_score - away_score
        mini_diff[away_id] += away_score - home_score
        if home_score > away_score:
            mini_points[home_id] += scoring.win
            mini_points[away_id] += scoring.loss
        elif home_score < away_score:
            mini_points[away_id] += scoring.win
            mini_points[home_id] += scoring.loss
        if home_score - away_score == 0:
            mini_points[home_id] += scoring.draw
            mini_points[away_id] += scoring.draw
    return sorted(
        group,
        key=lambda line: (
            -mini_points[line.team_id],
            -mini_diff[line.team_id],
            -line.difference,
            -line.score_for,
            line.disciplinary,
            line.name,
        ),
    )


def deduction_totals(repo: Repository, division_id: int) -> dict[int, int]:
    """Applied points deductions per team: decided cases only.

    An appealed case is not decided, so its deduction is suspended
    from the table until the appeal resolves -- the audit view shows
    it as recorded-but-not-applied in the meantime.
    """
    return {int(row["team_id"]): int(row["total"]) for row in repo.store.query(
        "SELECT c.team_id, SUM(c.points_deducted) AS total"
        " FROM discipline_cases c" + CASE_TEAM_JOIN +
        " WHERE t.division_id = ? AND c.status = 'decided'"
        " AND c.team_id IS NOT NULL GROUP BY c.team_id", (division_id,))}


def disciplinary_totals(repo: Repository, division_id: int) -> dict[int, int]:
    """Card points per team (yellow 1, red 3) for the tiebreak chain."""
    return {int(row["team_id"]): int(row["total"]) for row in repo.store.query(
        "SELECT e.team_id, SUM(" + CARD_POINTS_CASE + ") AS total"
        " FROM match_events e"
        + EVENT_FIXTURE_JOIN + " WHERE f.division_id = ?"
        " AND e.event_type IN ('yellow-card','red-card')"
        " AND e.status != 'void' GROUP BY e.team_id", (division_id,))}


def division_teams(repo: Repository, division_id: int) -> list[tuple[int, str]]:
    """Non-archived division teams as (id, name), name order."""
    return [(int(row["id"]), str(row["name"])) for row in repo.store.query(
        "SELECT id, name FROM teams WHERE division_id = ?"
        " AND status != 'archived' ORDER BY name", (division_id,))]


def standings(repo: Repository, division_id: int, *, as_of: str) -> list[dict[str, object]]:
    """Live table for a division counting verified/recorded results to as_of."""
    division, season = division_season(repo, division_id)
    table = compute_table(
        division_teams(repo, division_id),
        result_tuples(counted_results(repo, division_id, as_of=as_of)),
        scoring=scoring_of(season),
        deductions=deduction_totals(repo, division_id),
        disciplinary=disciplinary_totals(repo, division_id),
    )
    promotion = int(division["promotion_places"])
    relegation = int(division["relegation_places"])
    rows: list[dict[str, object]] = []
    for position, line in enumerate(table, start=1):
        zone = ""
        if promotion and position <= promotion:
            zone = "promotion"
        elif relegation and position > len(table) - relegation:
            zone = "relegation"
        rows.append(line.as_row(position, zone))
    return rows

def team_form(repo: Repository, team_id: int, *, as_of: str, limit: int = 5) -> list[Row]:
    form_through = parse_date(as_of, field="as_of").isoformat()
    return repo.store.query("SELECT f.id AS fixture_id, f.scheduled_on,"
        " CASE WHEN f.home_team_id = ? THEN 'home' ELSE 'away' END AS venue,"
        " CASE WHEN f.home_team_id = ? THEN r.home_score ELSE r.away_score END AS scored,"
        " CASE WHEN f.home_team_id = ? THEN r.away_score ELSE r.home_score END AS conceded"
        " FROM fixtures f JOIN results r ON r.fixture_id = f.id"
        " WHERE (f.home_team_id = ? OR f.away_team_id = ?)"
        " AND r.status != 'void' AND f.scheduled_on <= ?"
        " ORDER BY f.scheduled_on DESC, f.id DESC LIMIT ?",
        (team_id, team_id, team_id, team_id, team_id, form_through, limit),
    )


def season_outcomes( repo: Repository, division_id: int, *, as_of: str) -> dict[str, object]:
    """Champion/promotion/relegation picture at ``as_of``.

    ``complete`` is true only when no scheduled/confirmed/postponed fixture
    remains in the division; until then the leader is provisional and the
    zones are current positions, not final outcomes.
    """
    table = standings(repo, division_id, as_of=as_of)
    remaining = repo.store.scalar_int(
        "SELECT COUNT(*) FROM fixtures WHERE division_id = ?"
        " AND status IN ('scheduled','confirmed','postponed')",
        (division_id,),
    )
    played = repo.store.scalar_int(
        "SELECT COUNT(*) FROM fixtures WHERE division_id = ?"
        " AND status IN ('played','forfeited')",
        (division_id,),
    )
    return { "division_id": division_id,
        "as_of": as_of,
        "complete": remaining == 0 and played > 0,
        "fixtures_played": played,
        "fixtures_remaining": remaining,
        "champion": table[0]["team"] if table and remaining == 0 else None,
        "leader": table[0]["team"] if table else None,
        "promoted": [row["team"] for row in table
                     if row["zone"] == "promotion"],
        "relegated": [row["team"] for row in table
                      if row["zone"] == "relegation"],}
