"""Standings computation with a full tiebreak chain.

The table is a pure function of played results, points deductions and the
season scoring rules -- nothing is stored, so a corrected or voided result
recomputes the table exactly.  Tiebreak order: points, head-to-head points
among tied teams, head-to-head score difference, overall score difference,
scores for, disciplinary points (fewer is better), then team name for a
stable deterministic order.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    CARD_POINTS_CASE,
    CASE_TEAM_JOIN,
    EVENT_FIXTURE_JOIN,
    RESULT_FIXTURE_JOIN,
)
from seasonline.standings_table import (
    DEFAULT_SCORING,
    Scoring,
    TeamLine,
    compute_table,
    scoring_of,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

__all__ = ["DEFAULT_SCORING", "Scoring", "TeamLine", "compute_table", "scoring_of"]


def division_season(repo: Repository, division_id: int) -> tuple[Row, Row]:
    """Division plus its season: the pair every table view reasons over."""
    return repo.division_and_season(division_id)


def counted_results(repo: Repository, division_id: int, *, as_of: str) -> list[Row]:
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
        " FROM results r" + RESULT_FIXTURE_JOIN +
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
        raise RefusalError("standings_row_type", f"standings {key} is not an integer: {value!r}")
    return value


def deduction_totals(repo: Repository, division_id: int, *,
                     as_of: str) -> dict[int, int]:
    """Applied points deductions per team: decided cases only.

    An appealed case is not decided, so its deduction is suspended
    from the table until the appeal resolves -- the audit view shows
    it as recorded-but-not-applied in the meantime.  A deduction
    decided after ``as_of`` never leaks into an earlier table;
    legacy rows without a stored decision date still count, since
    their decision date is genuinely unknown.
    """
    through = parse_date(as_of, field="as_of").isoformat()
    return {int(row["team_id"]): int(row["total"]) for row in repo.store.query(
        "SELECT c.team_id, SUM(c.points_deducted) AS total"
        " FROM discipline_cases c" + CASE_TEAM_JOIN +
        " WHERE t.division_id = ? AND c.status = 'decided'"
        " AND c.team_id IS NOT NULL"
        " AND (c.decided_on IS NULL OR c.decided_on <= ?)"
        " GROUP BY c.team_id", (division_id, through))}


def disciplinary_totals(repo: Repository, division_id: int, *,
                        as_of: str) -> dict[int, int]:
    """Card points per team (yellow 1, red 3) for the tiebreak chain.

    Only cards on played/forfeited fixtures on or before ``as_of``
    count, so an as-of table never leaks future or unplayed cards.
    """
    through = parse_date(as_of, field="as_of").isoformat()
    return {int(row["team_id"]): int(row["total"]) for row in repo.store.query(
        "SELECT e.team_id, SUM(" + CARD_POINTS_CASE + ") AS total"
        " FROM match_events e"
        + EVENT_FIXTURE_JOIN + " WHERE f.division_id = ?"
        " AND e.event_type IN ('yellow-card','red-card')"
        " AND e.status != 'void' AND f.scheduled_on <= ?"
        " AND f.status IN ('played','forfeited') GROUP BY e.team_id",
        (division_id, through))}


def division_teams(repo: Repository, division_id: int) -> list[tuple[int, str]]:
    """Division teams as (id, name), name order.

    Archived teams with counted results stay: archiving a team that has
    played must not break the table its results belong to.  Archived
    teams with no results are excluded.
    """
    return [(int(row["id"]), str(row["name"])) for row in repo.store.query(
        "SELECT t.id, t.name FROM teams t WHERE t.division_id = ?"
        " AND (t.status != 'archived' OR EXISTS (SELECT 1 FROM fixtures f"
        " JOIN results r ON r.fixture_id = f.id WHERE f.division_id = ?"
        " AND r.status != 'void'"
        " AND t.id IN (f.home_team_id, f.away_team_id))) ORDER BY t.name",
        (division_id, division_id))]


def standings(repo: Repository, division_id: int, *, as_of: str) -> list[dict[str, object]]:
    """Live table for a division counting verified/recorded results to as_of."""
    division, season = division_season(repo, division_id)
    table = compute_table(division_teams(repo, division_id),
        result_tuples(counted_results(repo, division_id, as_of=as_of)), scoring=scoring_of(season),
        deductions=deduction_totals(repo, division_id, as_of=as_of),
        disciplinary=disciplinary_totals(repo, division_id, as_of=as_of),)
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
        (team_id, team_id, team_id, team_id, team_id, form_through, limit),)


def season_outcomes(repo: Repository, division_id: int, *, as_of: str) -> dict[str, object]:
    """Champion/promotion/relegation picture at ``as_of``.

    ``complete`` is true only when no scheduled/confirmed/postponed fixture
    remains in the division; until then the leader is provisional and the
    zones are current positions, not final outcomes.
    """
    table = standings(repo, division_id, as_of=as_of)
    remaining = repo.store.scalar_int("SELECT COUNT(*) FROM fixtures WHERE division_id = ?"
        " AND status IN ('scheduled','confirmed','postponed')", (division_id,),
    )
    played = repo.store.scalar_int("SELECT COUNT(*) FROM fixtures WHERE division_id = ?"
        " AND status IN ('played','forfeited')", (division_id,),
    )
    return {"division_id": division_id, "as_of": as_of,
        "complete": remaining == 0 and played > 0, "fixtures_played": played,
        "fixtures_remaining": remaining,
        "champion": table[0]["team"] if table and remaining == 0 and played else None,
        "leader": table[0]["team"] if table else None, "promoted": [row["team"] for row in table
                     if row["zone"] == "promotion"], "relegated": [row["team"] for row in table
                      if row["zone"] == "relegation"],}
