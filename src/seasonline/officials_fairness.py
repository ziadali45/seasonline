"""Workload fairness and fee statements for match officials.
Money is integer cents throughout; months are completion months, and every
aggregate is exact rather than rounded from a float.
"""

import dataclasses
from datetime import date

from seasonline import errors as _errors


@dataclasses.dataclass(frozen=True, slots=True)
class WorkloadEntry:
    official_id: int  # official whose load this row summarises
    assignments: int  # season-to-date appointments
    weekend_assignments: int
    travel_cents: int  # travel already reimbursed
    fee_cents: int  # fees already earned


@dataclasses.dataclass(slots=True, frozen=True)
class WorkloadAudit:
    officials: int
    total_assignments: int
    mean_assignments_hundredths: int
    min_assignments: int
    max_assignments: int
    spread: int
    weekend_assignments: int  # pool-wide weekend load
    travel_cents: int  # pool-wide travel payout
    payout_cents: int
    busiest_official_id: int
    lightest_official_id: int
    overloaded_ids: tuple[int, ...]


@dataclasses.dataclass(frozen=True, slots=True, eq=True)
class FeeRecord:
    official_id: int  # official who completed the assignment
    completed_on: date
    fee_cents: int  # fee for this one assignment
    travel_km: int  # kilometres claimed for this assignment


@dataclasses.dataclass(eq=True, frozen=True, slots=True)
class StatementLine:
    official_id: int  # statement recipient
    month: str
    assignments: int  # assignments inside this month
    fee_cents: int  # fees inside this month
    travel_cents: int  # travel inside this month
    total_cents: int  # statement line total cents


def workload_fairness(entries: tuple[WorkloadEntry, ...]) -> WorkloadAudit:
    """Audit how evenly assignments, weekend load and payout are spread.
    Overloaded is above ceiling(mean)+2 (an even pool flags nobody); ties for
    busiest/lightest break to the smaller id for reproducibility.
    """
    if not entries:
        raise _errors.InputError("workload_empty", "at least one workload entry is required")
    if len({entry.official_id for entry in entries}) != len(entries):
        raise _errors.InputError("duplicate_official", "workload official ids must be unique")
    for entry in entries:
        entry_checks = (
            (min(entry.assignments, entry.weekend_assignments) < 0, "workload_negative",
             "assignment counts must not be negative"),
            (entry.weekend_assignments > entry.assignments, "workload_inconsistent",
             "weekend assignments exceed total"),
            (min(entry.travel_cents, entry.fee_cents) < 0, "workload_negative",
             "travel and fee cents must not be negative"))
        for bad, err_code, err_text in entry_checks:
            if bad:
                raise _errors.InputError(err_code, err_text)
    total = sum(item.assignments for item in entries)
    travel_total = sum(item.travel_cents for item in entries)
    fee_total = sum(item.fee_cents for item in entries)
    threshold = (total + len(entries) - 1) // len(entries) + 2
    busiest = min(entries, key=lambda item: (-item.assignments, item.official_id))
    lightest = min(entries, key=lambda item: (item.assignments, item.official_id))
    overloaded = tuple(sorted(item.official_id for item in entries
                              if item.assignments > threshold))
    return WorkloadAudit(len(entries), total, total * 100 // len(entries),
                         lightest.assignments, busiest.assignments,
                         busiest.assignments - lightest.assignments,
                         sum(i.weekend_assignments for i in entries), travel_total,
                         travel_total + fee_total, busiest.official_id,
                         lightest.official_id, overloaded)


def monthly_statements(records: tuple[FeeRecord, ...],
                       travel_cents_per_km: int = 45) -> tuple[StatementLine, ...]:
    """Aggregate completed assignments into per-official monthly statements.
    Travel pays a flat rate a kilometre (45 cents unless overridden); lines
    sort by official then completion month.
    """
    if travel_cents_per_km < 0:
        raise _errors.InputError("invalid_travel_rate", "travel rate must not be negative")
    buckets: dict[tuple[int, str], list[int]] = {}
    for record in records:
        if record.official_id <= 0:
            raise _errors.InputError("invalid_fee_record", "official_id must be positive")
        if record.fee_cents < 0 or record.travel_km < 0:
            raise _errors.InputError("invalid_fee_record", "fee and travel must not be negative")
        month_key = f"{record.completed_on.year:04d}-{record.completed_on.month:02d}"
        old = buckets.get((record.official_id, month_key), [0, 0, 0])
        buckets[(record.official_id, month_key)] = [old[0] + 1, old[1] + record.fee_cents,
                                                    old[2] + record.travel_km * travel_cents_per_km]
    return tuple(StatementLine(official, month, amounts[0], amounts[1], amounts[2],
                               amounts[1] + amounts[2])
                 for (official, month), amounts in sorted(buckets.items()))
