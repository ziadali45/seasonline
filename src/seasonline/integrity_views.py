"""Integrity triage composite: one queue over cases and flags.

The monitoring boards each judge one pattern; this view joins
their flagged lines to the stored open discipline cases and
incidents so an integrity officer works one ordered queue.
Every item names its source kind and flag codes, and the
thresholds are the boards' declared defaults echoed here.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board, verdict_count
from seasonline.integrity_adapters import (
    season_conflict_register,
    season_discipline_anomalies,
    season_movement_patterns,
    season_official_pairings,
    season_result_patterns,
)
from seasonline.integrity_triage import TriageFact, triage_lines
from seasonline.repository import Repository
from seasonline.timeutil import parse_date
from seasonline.verdicts import board_str_list

# Fixture-to-division left join: cases and incidents may carry no
# fixture, so the season scope must survive a missing fixture row.
_FIXTURE_DIVISION_LEFT_JOIN = " LEFT JOIN divisions d ON d.id = f.division_id"


def _flagged(board: dict[str, object]) -> list[dict[str, object]]:
    flagged_lines = board.get("lines")
    if not isinstance(flagged_lines, list):
        return []
    return [row for row in flagged_lines if isinstance(row, dict)
            and row.get("verdict") == "flagged"]


def _club_flag_facts(board: dict[str, object], kind: str,
                     key: str) -> list[TriageFact]:
    """Flagged club board lines as triage facts, severity per flag.

    Discipline-anomaly and movement-pattern boards both name the
    club in one key and carry flag codes; composing their queue
    items in one place keeps severity and ref spelling identical
    for the two club-scoped sources.
    """
    return [TriageFact(kind, f"club:{row[key]}", str(row[key]),
                       len(board_str_list(row.get("flags"))) * 2, 0, "flagged",
                       tuple(board_str_list(row.get("flags"))))
            for row in _flagged(board)]


def season_integrity_triage(repo: Repository, season_id: int, *, as_of: str,
                            urgent_score: int = 60,
                            review_score: int = 30) -> dict[str, object]:
    """Ordered integrity queue for the season at ``as_of``."""
    _integritytriage_season, _integritytriage_day = repo.season_at(season_id, as_of)
    reading_day = parse_date(as_of, field="as_of")
    facts: list[TriageFact] = []
    for row in _flagged(season_result_patterns(repo, season_id, as_of=as_of)):
        facts.append(TriageFact("result_pattern", f"fixture:{row['fixture_id']}",
            f"{row['home']} v {row['away']}", int(str(row["severity"])),
            (reading_day - parse_date(str(row["on"]), field="on")).days,
            "flagged", tuple(board_str_list(row.get("flags")))))
    for row in _flagged(season_official_pairings(repo, season_id, as_of=as_of)):
        facts.append(TriageFact("official_pairing", f"official:{row['official_id']}",
            f"{row['official']} / {row['club']}", len(board_str_list(row.get("flags"))) * 2,
            0, "flagged", tuple(board_str_list(row.get("flags")))))
    discipline = season_discipline_anomalies(repo, season_id, as_of=as_of)
    facts.extend(_club_flag_facts(discipline, "discipline_anomaly", "subject"))
    movement = season_movement_patterns(repo, season_id, as_of=as_of)
    facts.extend(_club_flag_facts(movement, "movement_pattern", "club"))
    for row in _flagged(season_conflict_register(repo, season_id, as_of=as_of)):
        facts.append(TriageFact("conflict", f"official:{row['official_id']}",
            str(row["official"]), 4, 0, "flagged",
            tuple(board_str_list(row.get("flags")))))
    case_rows = repo.store.query(
        "SELECT c.id, c.offence, c.status, c.reported_on,"
        " COALESCE(t.club_name, t.name, p.full_name, 'unattributed') AS subject"
        " FROM discipline_cases c LEFT JOIN teams t ON t.id = c.team_id"
        " LEFT JOIN players p ON p.id = c.player_id"
        " LEFT JOIN fixtures f ON f.id = c.fixture_id" + _FIXTURE_DIVISION_LEFT_JOIN
        + " WHERE c.reported_on <= ? AND c.status IN"
        " ('reported','charged','hearing','appealed')"
        " AND (d.season_id = ? OR c.fixture_id IS NULL)"
        " ORDER BY c.reported_on, c.id", (as_of, season_id))
    for row in case_rows:
        facts.append(TriageFact("discipline_case", f"case:{row['id']}",
            str(row["subject"]), 5,
            (reading_day - parse_date(str(row["reported_on"]),
                                      field="reported_on")).days,
            str(row["status"]), (str(row["offence"]),)))
    incident_rows = repo.store.query(
        "SELECT i.id, i.severity, i.status, i.occurred_on, i.description"
        " FROM incidents i LEFT JOIN fixtures f ON f.id = i.fixture_id"
        + _FIXTURE_DIVISION_LEFT_JOIN
        + " WHERE i.occurred_on <= ? AND i.status IN ('reported','investigating')"
        " AND (d.season_id = ? OR i.fixture_id IS NULL)"
        " ORDER BY i.occurred_on, i.id", (as_of, season_id))
    severity_points = {"minor": 1, "moderate": 3, "serious": 5, "critical": 8}
    for row in incident_rows:
        facts.append(TriageFact("incident", f"incident:{row['id']}",
            str(row["description"]), severity_points.get(str(row["severity"]), 1),
            (reading_day - parse_date(str(row["occurred_on"]),
                                      field="occurred_on")).days,
            str(row["status"]), (str(row["severity"]),)))
    if not facts:
        return season_board(season_id, as_of, urgent_score=urgent_score,
            review_score=review_score, items=0, urgent=0, review=0, lines=[])
    board = triage_lines(facts, urgent_score=urgent_score, review_score=review_score)
    return season_board(season_id, as_of, urgent_score=urgent_score,
        review_score=review_score, items=len(board),
        urgent=verdict_count(board, "tri_verdict", "urgent"),
        review=verdict_count(board, "tri_verdict", "review"),
        lines=board_lines(board, ("kind", "tri_kind"), ("ref", "tri_ref"),
            ("subject", "tri_subject"), ("severity", "tri_severity"), ("age_days", "tri_age_days"),
            ("status", "tri_status"), ("flags", lambda row: list(row.tri_flags)),
            ("score", "tri_score"), ("verdict", "tri_verdict")))
