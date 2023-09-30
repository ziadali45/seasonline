"""Season lifecycle domain: counted facts, phase view, guarded moves.

Phase vocabulary and guard rules live in ``season_lifecycle`` (pure); this
module gathers the counts those guards reason over in one batched query,
refuses regress/skip moves with typed codes, and writes the transition
through the repository so every phase change is audited with its actor,
as-of date and blocker-free guard result.
"""

from __future__ import annotations

from dataclasses import asdict

from seasonline import season_lifecycle as life
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sql_shapes import FIXTURE_DIVISION_JOIN
from seasonline.store import Row
from seasonline.timeutil import parse_date

_LIVE = "('scheduled','confirmed','played','postponed','forfeited')"
_UNSETTLED = "('scheduled','confirmed','postponed')"
_OPEN_CASES = "('reported','charged','hearing','appealed')"
_OPEN_INVOICES = "('issued','part-paid','overdue')"


def _fixture_count(condition: str) -> str:
    """Count fixtures of the season matching ``condition`` (bound season id)."""
    return ("(SELECT COUNT(*) FROM fixtures f" + FIXTURE_DIVISION_JOIN
            + f" WHERE d.season_id = ? AND {condition})")


def season_facts(repo: Repository, season_id: int) -> life.SeasonFacts:
    """Every guard count for one season, gathered in a single query."""
    repo.get("season", season_id)
    counts = (
        ("divisions", "(SELECT COUNT(*) FROM divisions WHERE season_id = ?)"),
        ("short_divisions",
         "(SELECT COUNT(*) FROM divisions d WHERE d.season_id = ? AND"
         " (SELECT COUNT(*) FROM teams t WHERE t.division_id = d.id"
         "  AND t.status = 'active') < 2)"),
        ("pending_registrations",
         "(SELECT COUNT(*) FROM registrations WHERE season_id = ?"
         " AND status = 'pending')"),
        ("fixtures_total", _fixture_count(f"f.status IN {_LIVE}")),
        ("divisions_without_fixtures",
         "(SELECT COUNT(*) FROM divisions d WHERE d.season_id = ?"
         f" AND NOT EXISTS (SELECT 1 FROM fixtures f"
         f"  WHERE f.division_id = d.id AND f.status IN {_LIVE}))"),
        ("fixtures_without_venue",
         _fixture_count(f"f.status IN {_LIVE} AND f.venue_id IS NULL")),
        ("unsettled_fixtures", _fixture_count(f"f.status IN {_UNSETTLED}")),
        ("brackets_total",
         "(SELECT COUNT(*) FROM playoff_brackets b JOIN divisions d"
         " ON d.id = b.division_id WHERE d.season_id = ?)"),
        ("brackets_open",
         "(SELECT COUNT(*) FROM playoff_brackets b JOIN divisions d"
         " ON d.id = b.division_id WHERE d.season_id = ?"
         " AND b.status NOT IN ('complete','archived'))"),
        ("awards_open",
         "(SELECT COUNT(*) FROM awards WHERE season_id = ?"
         " AND status IN ('nominated','shortlisted'))"),
        ("open_cases",
         "(SELECT COUNT(*) FROM discipline_cases c"
         " LEFT JOIN fixtures f ON f.id = c.fixture_id"
         " LEFT JOIN divisions fd ON fd.id = f.division_id"
         " LEFT JOIN teams t ON t.id = c.team_id"
         " LEFT JOIN divisions td ON td.id = t.division_id"
         f" WHERE c.status IN {_OPEN_CASES}"
         " AND (fd.season_id = ? OR td.season_id = ?))"),
        ("open_balance_cents",
         "(SELECT COALESCE(SUM(balance_cents), 0) FROM invoices"
         f" WHERE season_id = ? AND status IN {_OPEN_INVOICES}"
         " AND balance_cents > 0)"),
        ("active_suspensions",
         "(SELECT COUNT(*) FROM suspensions s"
         " JOIN discipline_cases c ON c.id = s.case_id"
         " JOIN fixtures f ON f.id = c.fixture_id"
         " JOIN divisions d ON d.id = f.division_id"
         " WHERE d.season_id = ? AND s.status = 'active')"),
        ("played_fixtures",
         _fixture_count("f.status IN ('played','forfeited')")),
    )
    sql = "SELECT " + ", ".join(f"{expr} AS {name}" for name, expr in counts)
    row = repo.store.query_one(sql, (season_id,) * sql.count("?"))
    if row is None:  # aggregate SELECT always returns one row
        raise RefusalError("season_facts_missing", f"season {season_id} vanished")
    return life.SeasonFacts(**{key: int(row[key]) for key in row})


def _dates(season: Row) -> life.SeasonDates:
    return life.SeasonDates(
        starts_on=parse_date(str(season["starts_on"]), field="starts_on"),
        ends_on=parse_date(str(season["ends_on"]), field="ends_on"),
        registration_opens_on=parse_date(str(season["registration_opens_on"]),
                                         field="registration_opens_on"),
        registration_closes_on=parse_date(str(season["registration_closes_on"]),
                                          field="registration_closes_on"))


def season_phase(repo: Repository, season_id: int, *, as_of: str) -> dict[str, object]:
    """Current phase, reachable targets and each target's blockers."""
    season = repo.get("season", season_id)
    phase = life.phase_of_status(str(season["status"]))
    facts = season_facts(repo, season_id)
    targets = {
        target: list(life.blockers_for(target, facts, _dates(season),
                                       parse_date(as_of, field="as_of")))
        for target in life.allowed_targets(phase)
    }
    return {"season_id": season_id, "season": season["name"], "phase": phase,
            "status": season["status"], "as_of": as_of,
            "next_phase": life.next_phase(phase), "targets": targets,
            "facts": asdict(facts)}
