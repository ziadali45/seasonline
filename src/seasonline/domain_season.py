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
from seasonline.store import Row
from seasonline.timeutil import parse_date

_LIVE = "('scheduled','confirmed','played','postponed','forfeited')"
_UNSETTLED = "('scheduled','confirmed','postponed')"
_OPEN_CASES = "('reported','charged','hearing','appealed')"
_OPEN_INVOICES = "('issued','part-paid','overdue')"


def season_facts(repo: Repository, season_id: int) -> life.SeasonFacts:
    """Every guard count for one season, gathered in a single query."""
    repo.get("season", season_id)
    row = repo.store.query_one(
        "SELECT"
        " (SELECT COUNT(*) FROM divisions WHERE season_id = ?) AS divisions,"
        " (SELECT COUNT(*) FROM divisions d WHERE d.season_id = ? AND"
        "   (SELECT COUNT(*) FROM teams t WHERE t.division_id = d.id"
        "    AND t.status = 'active') < 2) AS short_divisions,"
        " (SELECT COUNT(*) FROM registrations WHERE season_id = ?"
        "  AND status = 'pending') AS pending_registrations,"
        f" (SELECT COUNT(*) FROM fixtures f JOIN divisions d"
        f"   ON d.id = f.division_id WHERE d.season_id = ?"
        f"   AND f.status IN {_LIVE}) AS fixtures_total,"
        " (SELECT COUNT(*) FROM divisions d WHERE d.season_id = ? AND NOT EXISTS"
        f"   (SELECT 1 FROM fixtures f WHERE f.division_id = d.id"
        f"    AND f.status IN {_LIVE})) AS divisions_without_fixtures,"
        f" (SELECT COUNT(*) FROM fixtures f JOIN divisions d"
        f"   ON d.id = f.division_id WHERE d.season_id = ?"
        f"   AND f.status IN {_LIVE} AND f.venue_id IS NULL)"
        "   AS fixtures_without_venue,"
        f" (SELECT COUNT(*) FROM fixtures f JOIN divisions d"
        f"   ON d.id = f.division_id WHERE d.season_id = ?"
        f"   AND f.status IN {_UNSETTLED}) AS unsettled_fixtures,"
        " (SELECT COUNT(*) FROM playoff_brackets b JOIN divisions d"
        "   ON d.id = b.division_id WHERE d.season_id = ?) AS brackets_total,"
        " (SELECT COUNT(*) FROM playoff_brackets b JOIN divisions d"
        "   ON d.id = b.division_id WHERE d.season_id = ?"
        "   AND b.status NOT IN ('complete','archived')) AS brackets_open,"
        " (SELECT COUNT(*) FROM awards WHERE season_id = ?"
        "  AND status IN ('nominated','shortlisted')) AS awards_open,"
        " (SELECT COUNT(*) FROM discipline_cases c"
        "   LEFT JOIN fixtures f ON f.id = c.fixture_id"
        "   LEFT JOIN divisions fd ON fd.id = f.division_id"
        "   LEFT JOIN teams t ON t.id = c.team_id"
        "   LEFT JOIN divisions td ON td.id = t.division_id"
        f"   WHERE c.status IN {_OPEN_CASES}"
        "   AND (fd.season_id = ? OR td.season_id = ?)) AS open_cases,"
        f" (SELECT COALESCE(SUM(balance_cents), 0) FROM invoices"
        f"   WHERE season_id = ? AND status IN {_OPEN_INVOICES}"
        "   AND balance_cents > 0) AS open_balance_cents,"
        " (SELECT COUNT(*) FROM suspensions s"
        "   JOIN discipline_cases c ON c.id = s.case_id"
        "   JOIN fixtures f ON f.id = c.fixture_id"
        "   JOIN divisions d ON d.id = f.division_id"
        "   WHERE d.season_id = ? AND s.status = 'active')"
        "   AS active_suspensions,"
        f" (SELECT COUNT(*) FROM fixtures f JOIN divisions d"
        f"   ON d.id = f.division_id WHERE d.season_id = ?"
        "   AND f.status IN ('played','forfeited')) AS played_fixtures",
        (season_id,) * 15,
    )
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
