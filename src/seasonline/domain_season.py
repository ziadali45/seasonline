"""Season lifecycle domain: counted facts, phase view, guarded moves.

Phase vocabulary and guard rules live in ``season_lifecycle`` (pure); this
module gathers the counts those guards reason over in one batched query,
refuses regress/skip moves with typed codes, and writes the transition
through the repository so every phase change is audited with its actor,
as-of date and blocker-free guard result.
"""

from __future__ import annotations

import json
from dataclasses import asdict

from seasonline import season_lifecycle as life
from seasonline.errors import RefusalError
from seasonline.repository import Repository, atomic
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
    _phase_season = repo.get("season", season_id)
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


#: Phase sets gating verbs, defined by the pure lifecycle module.
SCHEDULING_PHASES = life.SCHEDULING_PHASES
PLAYING_PHASES = life.PLAYING_PHASES


def _season_and_phase(repo: Repository, season_id: int) -> tuple[Row, str]:
    """Season row plus its phase name, the pair every verb here needs."""
    advance_season = repo.get("season", season_id)
    return advance_season, life.phase_of_status(str(advance_season["status"]))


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
    season, phase = _season_and_phase(repo, season_id)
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


def _move(repo: Repository, season_id: int, target: str, *, as_of: str,
          actor: str, at: str, reason: str) -> dict[str, object]:
    """One guarded phase move; caller holds the transaction boundary."""
    season, current = _season_and_phase(repo, season_id)
    kind = life.classify_move(current, target)
    if kind == "same":
        raise RefusalError("season_phase_same",
                           f"season is already in {target}")
    if kind == "regress":
        raise RefusalError("season_phase_regress",
                           f"season cannot regress {current} -> {target}")
    if kind == "skip":
        raise RefusalError("season_phase_skip",
                           f"season cannot skip {current} -> {target}; "
                           f"next is {life.next_phase(current)}")
    blockers = life.blockers_for(target, season_facts(repo, season_id),
                                 _dates(season), parse_date(as_of, field="as_of"))
    if blockers:
        raise RefusalError("season_phase_blocked",
                           f"{current} -> {target} blocked: "
                           + "; ".join(blockers))
    audit_reason = f"phase {current}->{target} as_of {as_of}"
    if reason.strip():
        audit_reason += f": {reason.strip()}"
    moved = repo.domain_transition("season", season_id,
                                   life.status_of_phase(target), actor, at,
                                   reason=audit_reason)
    return {"season_id": season_id, "from_phase": current, "phase": target,
            "status": moved["status"], "as_of": as_of, "blockers": []}


@atomic("advance_season", as_of=True)
def advance_season(repo: Repository, season_id: int, *, as_of: str,
                   actor: str, at: str, target: str = "",
                   reason: str = "") -> dict[str, object]:
    """Advance one phase (or to the named adjacent ``target``), guarded.

    Naming a non-adjacent target refuses as skip/regress rather than
    silently stepping once, so scripts cannot drift from the lifecycle.
    """
    _season, current = _season_and_phase(repo, season_id)
    wanted = target or life.next_phase(current) or ""
    if not wanted:
        raise RefusalError("season_phase_terminal",
                           "season is archived; no further phase")
    return _move(repo, season_id, wanted, as_of=as_of, actor=actor, at=at,
                 reason=reason)


@atomic("archive_season", as_of=True)
def archive_season(repo: Repository, season_id: int, *, as_of: str,
                   actor: str, at: str, reason: str = "") -> dict[str, object]:
    """Archive from complete, or early from setup/registration, guarded."""
    return _move(repo, season_id, "archive", as_of=as_of, actor=actor, at=at,
                 reason=reason)


def phase_gate_blocker(repo: Repository, season_id: int,
                       allowed: tuple[str, ...]) -> str | None:
    """Blocker text when the season phase forbids a verb, else None."""
    _season, phase = _season_and_phase(repo, season_id)
    if phase in allowed:
        return None
    return (f"season is in {phase}; this needs "
            + " or ".join(allowed))


def require_phase(repo: Repository, season_id: int,
                  allowed: tuple[str, ...]) -> None:
    """Raise the phase-gate refusal unless the season is in an allowed phase."""
    blocker = phase_gate_blocker(repo, season_id, allowed)
    if blocker:
        raise RefusalError("season_phase_gate", blocker)


def season_timeline(repo: Repository, season_id: int) -> dict[str, object]:
    """Phase history from the audit log: who moved the season, when, why.

    Transition audit rows carry from/to statuses and the recorded reason
    (phase move plus as-of date); creation opens the timeline.  Rows are
    returned in audit order, which is the order moves actually happened.
    """
    season, phase = _season_and_phase(repo, season_id)
    audit_rows = repo.store.query(
        "SELECT id, at, actor, action, detail FROM audit_log"
        " WHERE entity = 'season' AND entity_id = ? ORDER BY id",
        (season_id,))
    events: list[dict[str, object]] = []
    for row in audit_rows:
        detail = json.loads(str(row["detail"] or "{}"))
        event: dict[str, object] = {
            "audit_id": row["id"], "at": row["at"], "actor": row["actor"],
            "action": row["action"]}
        if row["action"] == "transition":
            event["from_phase"] = life.phase_of_status(str(detail["from"]))
            event["phase"] = life.phase_of_status(str(detail["to"]))
            event["reason"] = detail.get("reason", "")
        elif row["action"] == "create":
            event["phase"] = life.phase_of_status(str(detail["status"]))
        events.append(event)
    return {"season_id": season_id, "season": season["name"],
            "phase": phase, "events": events}
