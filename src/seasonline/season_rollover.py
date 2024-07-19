"""Season rollover planning: what carries, resets or archives.

Closing a season is not deleting it.  Some entities walk into
next season unchanged (venues, officials, players), some reset
to a clean slate (registrations, suspensions served), and some
freeze as the historical record (fixtures, results, honours).
The plan judges stored counts against that policy at an explicit
date and names every blocker -- open discipline, unsettled
money, unplayed fixtures -- before an operator archives.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _rollover_bad
from seasonline.money import basis_points_of

# Entity -> rollover disposition.  Carry means the row itself
# continues; reset means a fresh row next season replaces it;
# archive means the row freezes as history and never edits again.
ROLLOVER_POLICY: dict[str, str] = {
    "league": "carry", "venue": "carry", "official": "carry",
    "player": "carry", "sponsor": "carry", "document": "carry",
    "team": "reset", "division": "reset", "registration": "reset",
    "fee-schedule": "reset", "kit-item": "reset",
    "season": "archive", "fixture": "archive", "result": "archive",
    "match-event": "archive", "team-sheet": "archive",
    "discipline-case": "archive", "suspension": "archive",
    "appeal": "archive", "award": "archive",
    "honours-ceremony": "archive", "invoice": "archive",
    "payment": "archive", "incident": "archive",
    "playoff-bracket": "archive", "bracket-slot": "archive",
}


class RolloverCount(NamedTuple):
    """Stored rows of one entity at rollover reading time."""

    rollover_entity: str
    rollover_rows: int
    rollover_open_rows: int = 0


class RolloverLine(NamedTuple):
    """One entity's disposition with its row counts beside it."""

    line_entity: str
    line_disposition: str
    line_rows: int
    line_open_rows: int
    line_share_bp: int


class RolloverPlan(NamedTuple):
    """Whole-season rollover verdict with blockers in policy order."""

    plan_lines: tuple[RolloverLine, ...]
    plan_carry_rows: int
    plan_reset_rows: int
    plan_archive_rows: int
    plan_blockers: tuple[str, ...]
    plan_ready: bool


def rollover_plan(counts: Sequence[RolloverCount], *, as_of: date,
                  season_ends_on: date) -> RolloverPlan:
    """Judge a season's entities for rollover at ``as_of``.

    Open rows block only where they would be lost or falsified:
    an open discipline case, unsettled invoice or unplayed
    fixture archived as-is would freeze a lie, while an open
    registration simply resets.  Rollover before the season end
    date is itself a blocker, never a silent early archive.
    Entities outside the policy refuse -- a new entity must be
    classified before its first rollover, not guessed at.
    """
    _rollover_bad(not counts, "rollover_counts_empty",
                  "at least one entity count is required")
    _rollover_bad(any(count.rollover_entity not in ROLLOVER_POLICY
                      for count in counts), "rollover_entity_unknown",
                  "every rollover entity needs a policy disposition")
    entities = [count.rollover_entity for count in counts]
    _rollover_bad(len(set(entities)) != len(entities),
                  "rollover_entity_duplicate",
                  "an entity is counted once on a rollover plan")
    _rollover_bad(any(count.rollover_rows < 0 or count.rollover_open_rows < 0
                      or count.rollover_open_rows > count.rollover_rows
                      for count in counts), "rollover_counts",
                  "open rows must lie within the entity row count")
    total_rows = sum(count.rollover_rows for count in counts)
    plan_lines = tuple(RolloverLine(
        line_entity=count.rollover_entity,
        line_disposition=ROLLOVER_POLICY[count.rollover_entity],
        line_rows=count.rollover_rows,
        line_open_rows=count.rollover_open_rows,
        line_share_bp=basis_points_of(count.rollover_rows, total_rows))
        for count in sorted(counts, key=lambda item: item.rollover_entity))
    rollover_blockers: list[str] = []
    if as_of < season_ends_on:
        rollover_blockers.append(f"season_not_ended:{season_ends_on.isoformat()}")
    blocking_open = {"discipline-case": "open_discipline_cases",
                     "invoice": "unsettled_invoices",
                     "fixture": "unplayed_fixtures",
                     "appeal": "open_appeals",
                     "incident": "open_incidents"}
    for count in counts:
        blocker_code = blocking_open.get(count.rollover_entity)
        if blocker_code and count.rollover_open_rows:
            rollover_blockers.append(f"{blocker_code}:{count.rollover_open_rows}")
    totals = {disposition: sum(
        line.line_rows for line in plan_lines
        if line.line_disposition == disposition)
        for disposition in ("carry", "reset", "archive")}
    return RolloverPlan(
        plan_lines=plan_lines, plan_carry_rows=totals["carry"],
        plan_reset_rows=totals["reset"],
        plan_archive_rows=totals["archive"],
        plan_blockers=tuple(rollover_blockers),
        plan_ready=not rollover_blockers)


class ArchiveAuditLine(NamedTuple):
    """One entity judged: expected rows against archived rows."""

    audit_entity: str
    audit_expected: int
    audit_archived: int
    audit_missing: int
    audit_extra: int
    audit_status: str


class ArchiveAudit(NamedTuple):
    """Archive completeness verdict with exact gaps named."""

    audit_lines: tuple[ArchiveAuditLine, ...]
    audit_expected_rows: int
    audit_archived_rows: int
    audit_completeness_bp: int
    audit_complete: bool
    audit_problem_entities: tuple[str, ...]


def archive_completeness(expected: Sequence[RolloverCount],
                         archived: Sequence[RolloverCount]) -> ArchiveAudit:
    """Judge an archive against the live season it claims to hold.

    Missing rows are history lost; extra rows are another
    season leaking in.  Both fail completeness -- an archive
    with more rows than the season is not generous, it is wrong.
    Entities present on only one side judge against zero on the
    other, so a silently dropped entity cannot pass unnoticed.
    """
    _rollover_bad(not expected, "archive_expected_empty",
                  "at least one expected entity count is required")
    for side_counts, side_name in ((expected, "expected"),
                                   (archived, "archived")):
        side_entities = [count.rollover_entity for count in side_counts]
        _rollover_bad(len(set(side_entities)) != len(side_entities),
                      "archive_entity_duplicate",
                      f"an entity is counted once on the {side_name} side")
        _rollover_bad(any(count.rollover_rows < 0 for count in side_counts),
                      "archive_counts_negative",
                      f"{side_name} row counts must not be negative")
    expected_by = {count.rollover_entity: count.rollover_rows
                   for count in expected}
    archived_by = {count.rollover_entity: count.rollover_rows
                   for count in archived}
    audit_lines: list[ArchiveAuditLine] = []
    for entity_name in sorted(set(expected_by) | set(archived_by)):
        expected_rows = expected_by.get(entity_name, 0)
        archived_rows = archived_by.get(entity_name, 0)
        missing_rows = max(expected_rows - archived_rows, 0)
        extra_rows = max(archived_rows - expected_rows, 0)
        status = ("complete" if missing_rows == 0 and extra_rows == 0
                  else "missing_rows" if missing_rows else "extra_rows")
        audit_lines.append(ArchiveAuditLine(
            audit_entity=entity_name, audit_expected=expected_rows,
            audit_archived=archived_rows, audit_missing=missing_rows,
            audit_extra=extra_rows, audit_status=status))
    expected_total = sum(expected_by.values())
    matched_rows = sum(min(line.audit_expected, line.audit_archived)
                       for line in audit_lines)
    problems = tuple(line.audit_entity for line in audit_lines
                     if line.audit_status != "complete")
    return ArchiveAudit(
        audit_lines=tuple(audit_lines),
        audit_expected_rows=expected_total,
        audit_archived_rows=sum(archived_by.values()),
        audit_completeness_bp=basis_points_of(matched_rows, expected_total),
        audit_complete=not problems, audit_problem_entities=problems)
