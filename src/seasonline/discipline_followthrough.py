"""Discipline follow-through: serving ledgers and appeal effects.

A suspension is served fixture by fixture, sometimes across
competitions, and an appeal outcome changes what remains of a ban,
fine and points deduction.  This module judges both from plain
values so the domain adapter only gathers stored rows: every fixture
in the ledger is named counted or ignored with its reason, and every
appeal effect is exact integer arithmetic with its rounding stated.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import NamedTuple

from seasonline.errors import require_input, require_positive
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict

SERVED_FIXTURE_STATUSES = ("played", "forfeited")
UPCOMING_FIXTURE_STATUSES = ("scheduled", "confirmed")


class ServingFixture(NamedTuple):
    """One fixture of the suspended player's team, as stored."""

    fixture_id: int
    division_id: int
    scheduled_on: str
    status: str


class ServingEntry(NamedTuple):
    """One ledger line: a fixture counted, or ignored with its reason."""

    fixture_id: int
    division_id: int
    scheduled_on: str
    counted: bool
    reason: str


class DivisionServing(NamedTuple):
    """Counted and ignored fixtures within one competition."""

    division_id: int
    counted: int
    ignored: int


@dataclass(frozen=True, slots=True)
class ServingLedger(BlockerVerdict):
    """Fixture-by-fixture serving judgement for one suspension."""

    matches_banned: int
    scope_division_id: int | None
    entries: tuple[ServingEntry, ...]
    by_division: tuple[DivisionServing, ...]
    served: int
    remaining: int
    over_served: int
    completed_on: str | None
    next_counting_fixture_id: int | None
    blockers: tuple[str, ...] = ()


def assess_serving_ledger(
        *, matches_banned: int, starts_on: str,
        scope_division_id: int | None, fixtures: Iterable[ServingFixture],
        as_of: str) -> ServingLedger:
    """Judge which fixtures serve a ban, competition by competition.

    A fixture counts when the player's team played or forfeited it on
    or after the suspension start and on or before ``as_of``, in the
    scoped division when the case named one.  Fixtures past the ban
    still count and surface as ``over_served`` -- the ledger reports
    what happened, it does not rewrite it.  The next counting fixture
    is the earliest scheduled or confirmed in-scope fixture after
    ``as_of``; postponed fixtures never decrement the counter.
    """
    require_positive(matches_banned, "matches_banned",
                     f"matches banned must be positive, got {matches_banned}")
    start_day = parse_date(starts_on, field="starts_on")
    ledger_day = parse_date(as_of, field="as_of")
    require_input(ledger_day >= start_day, "serving_as_of",
                  "as_of must not precede the suspension start")
    ordered = sorted(fixtures, key=lambda row: (row.scheduled_on, row.fixture_id))
    ledger_entries: list[ServingEntry] = []
    division_counts: dict[int, list[int]] = {}
    served_total = 0
    completion_day: str | None = None
    next_counting: int | None = None
    for fixture_row in ordered:
        fixture_day = parse_date(fixture_row.scheduled_on, field="scheduled_on")
        in_scope = (scope_division_id is None
                    or fixture_row.division_id == scope_division_id)
        counted = False
        if fixture_day < start_day:
            entry_reason = "before_start"
        elif not in_scope:
            entry_reason = "wrong_division"
        elif fixture_row.status not in SERVED_FIXTURE_STATUSES:
            entry_reason = "not_played"
            if (fixture_row.status in UPCOMING_FIXTURE_STATUSES
                    and fixture_day > ledger_day and next_counting is None):
                next_counting = fixture_row.fixture_id
        elif fixture_day > ledger_day:
            entry_reason = "after_as_of"
        else:
            counted = True
            served_total += 1
            entry_reason = "counted" if served_total <= matches_banned else "beyond_ban"
            if served_total == matches_banned:
                completion_day = fixture_day.isoformat()
        ledger_entries.append(ServingEntry(
            fixture_id=fixture_row.fixture_id,
            division_id=fixture_row.division_id,
            scheduled_on=fixture_day.isoformat(), counted=counted,
            reason=entry_reason))
        bucket = division_counts.setdefault(fixture_row.division_id, [0, 0])
        bucket[0 if counted else 1] += 1
    return ServingLedger(
        matches_banned=matches_banned, scope_division_id=scope_division_id,
        entries=tuple(ledger_entries),
        by_division=tuple(DivisionServing(division_id, counts[0], counts[1])
                          for division_id, counts in sorted(division_counts.items())),
        served=served_total,
        remaining=max(0, matches_banned - served_total),
        over_served=max(0, served_total - matches_banned),
        completed_on=completion_day,
        next_counting_fixture_id=next_counting)
