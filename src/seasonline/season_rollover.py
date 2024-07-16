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
