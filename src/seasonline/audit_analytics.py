"""Pure analytics over hash-chained audit rows (dicts or 9-tuples: id, at,
actor, action, entity, entity_id, detail, prev_hash, hash).  Detail may be
a mapping or stored JSON text; ``at`` must carry an offset.  Rows process
in (at, id) order, chain checks in id order and compare links only.
Reversal windows include both ends; velocity windows are [start, start+
span); off-hours uses each row's wall time, start in and end out.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, time, timedelta, timezone
from itertools import groupby
from typing import NamedTuple

from seasonline.errors import InputError
from seasonline.errors import is_int_at_least as _positive
from seasonline.errors import refuse_input_if as _refuse

_FIELDS = ("id", "at", "actor", "action", "entity", "entity_id", "detail", "prev_hash", "hash")
_UNDO_ACTIONS = frozenset({"void", "cancel", "reverse", "voided", "cancelled", "reversed"})
_UNDO_STATES = frozenset({"void", "voided", "cancelled", "canceled", "reversed"})
class AuditRow(NamedTuple):
    row_id: int
    at: datetime
    actor: str  # audit row actor
    action: str
    entity: str
    entity_id: int | None
    detail: Mapping[str, object]
    prev_hash: str
    digest: str
class ActivitySummary(NamedTuple):
    by_actor: tuple[tuple[str, int], ...]
    by_action: tuple[tuple[str, int], ...]
    by_entity: tuple[tuple[str, int], ...]
    by_day: tuple[tuple[str, int], ...]
class Reversal(NamedTuple):
    entity: str
    entity_id: int
    actor: str  # reversal actor
    create_id: int
    reversal_id: int
    kind: str  # reversal kind
    elapsed_seconds: int
class OffHours(NamedTuple):
    audit_id: int
    actor: str  # off hours actor
    reason: str
class Burst(NamedTuple):
    actor: str  # burst actor
    window_start: str
    audit_ids: tuple[int, ...]
class HistoryEntry(NamedTuple):
    audit_id: int
    at: str
    action: str
    status_before: str | None
    status_after: str | None
    reason: str | None
    continuous: bool
class ChainGap(NamedTuple):
    audit_id: int
    kind: str  # chain gap kind
    expected_prev: str
    actual_prev: str
class ChainReport(NamedTuple):
    ok: bool
    gaps: tuple[ChainGap, ...]
    duplicate_hashes: tuple[tuple[str, tuple[int, ...]], ...]
    head_hash: str | None
def _text(value: object, code: str, label: str) -> str:
    _refuse(not isinstance(value, str) or not value.strip(), code, f"{label} {value!r}")
    return value.strip() if isinstance(value, str) else ""
def _moment(value: object) -> datetime:
    parsed: datetime | None = value if isinstance(value, datetime) else None
    if isinstance(value, str):
        text = value.strip()
        try:
            parsed = datetime.fromisoformat(text[:-1] + "+00:00" if text[-1:] in "Zz" else text)
        except ValueError:
            parsed = None
    _refuse(parsed is None, "audit_time_invalid", f"at {value!r}")
    moment_moment = parsed if parsed is not None else datetime.min.replace(tzinfo=timezone.utc)
    _refuse(moment_moment.utcoffset() is None, "audit_time_naive", f"at {value!r} lacks an offset")
    return moment_moment
def _detail(value: object) -> dict[str, object]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = None
    detail_bad = not isinstance(value, Mapping) or not all(isinstance(k, str) for k in value)
    _refuse(detail_bad, "audit_detail_invalid", f"detail {value!r}")
    return {str(k): v for k, v in value.items()} if isinstance(value, Mapping) else {}
def _coerce(row: object) -> AuditRow:
    if isinstance(row, Mapping):
        missing = [coerce_field for coerce_field in _FIELDS if coerce_field not in row]
        _refuse(bool(missing), "audit_field_missing", f"missing {missing}")
        values = tuple(row[coerce_field] for coerce_field in _FIELDS)
    if isinstance(row, tuple) and len(row) == len(_FIELDS):
        values = row
    if not isinstance(row, (Mapping, tuple)) or (
            isinstance(row, tuple) and len(row) != len(_FIELDS)):
        raise InputError("audit_row_shape", f"not a mapping or 9-tuple: {row!r}")
    coerce_row_id, coerce_at, actor, action, entity, target, coerce_detail, prev, digest = values
    _refuse(not _positive(coerce_row_id, 1), "audit_id_invalid", f"id {coerce_row_id!r}")
    _refuse(target is not None and not _positive(target, 1),
            "audit_entity_id_invalid", f"{target!r}")
    _refuse(not isinstance(prev, str) or not prev.strip(), "audit_prev_hash_invalid", f"{prev!r}")
    _refuse(not isinstance(digest, str) or not digest.strip(), "audit_hash_invalid", f"{digest!r}")
    return AuditRow(coerce_row_id if type(coerce_row_id) is int else 0, _moment(coerce_at),
        _text(actor, "audit_actor_bad", "actor"), _text(action, "audit_action_bad", "action"),
        _text(entity, "audit_entity_bad", "entity"), target if type(target) is int else None,
        _detail(coerce_detail), prev if isinstance(prev, str) else "",
        digest if isinstance(digest, str) else "")
def _rows(rows: Sequence[object]) -> tuple[AuditRow, ...]:
    parsed = tuple(sorted((_coerce(row) for row in rows), key=lambda r: (r.at, r.row_id)))
    _refuse(len({r.row_id for r in parsed}) != len(parsed), "audit_id_duplicate", "duplicate id")
    return parsed
def _ranked(counts: Counter[str]) -> tuple[tuple[str, int], ...]:
    return tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0])))

def activity_summary(rows: Sequence[object]) -> ActivitySummary:
    activity_audit = _rows(rows)
    return ActivitySummary(_ranked(Counter(r.actor for r in activity_audit)),
                           _ranked(Counter(r.action for r in activity_audit)),
                           _ranked(Counter(r.entity for r in activity_audit)),
        tuple(sorted(Counter(r.at.date().isoformat() for r in activity_audit).items())))

def reversal_patterns(rows: Sequence[object], *, window_minutes: int) -> tuple[Reversal, ...]:
    _refuse(not _positive(window_minutes, 0), "reversal_window_invalid", f"{window_minutes!r}")
    reversal_span = timedelta(minutes=window_minutes)
    reversal_pending: dict[tuple[str, int, str], list[AuditRow]] = {}
    found: list[Reversal] = []
    for row in [item for item in _rows(rows) if item.entity_id is not None]:
        key = (row.entity, int(row.entity_id or 0), row.actor)
        to = row.detail.get("to")
        undoing = row.action in _UNDO_ACTIONS or (row.action == "transition" and to in _UNDO_STATES)
        if row.action == "create":
            reversal_pending.setdefault(key, []).append(row)
        elif undoing:
            reversal_queue = reversal_pending.get(key, [])
            while reversal_queue and row.at - reversal_queue[0].at > reversal_span:
                reversal_queue.pop(0)
            if reversal_queue:
                reversal_created = reversal_queue.pop(0)
                reversal_kind = row.action if row.action in _UNDO_ACTIONS else str(to)
                found.append(Reversal(row.entity, key[1], row.actor, reversal_created.row_id,
                    row.row_id, reversal_kind, int((row.at - reversal_created.at).total_seconds())))
    return tuple(found)

def off_hours(rows: Sequence[object], *, day_start: time, day_end: time,
              workdays: Collection[int]) -> tuple[OffHours, ...]:
    _refuse(bool(day_start.tzinfo or day_end.tzinfo), "off_hours_time_aware", f"{day_start}")
    _refuse(day_start >= day_end, "off_hours_window_invalid", f"{day_start}..{day_end}")
    off_days = set(workdays)
    _refuse(any(type(off_day) is not int or not 0 <= off_day <= 6 for off_day in off_days),
            "off_hours_weekday_invalid", f"workdays {sorted(off_days, key=repr)}")
    off_flagged: list[OffHours] = []
    for row in _rows(rows):
        off_wall = row.at.time()
        off_reason = ("non_workday" if row.at.weekday() not in off_days else "before_hours"
                  if off_wall < day_start else "after_hours" if off_wall >= day_end else "")
        off_flagged += [OffHours(row.row_id, row.actor, off_reason)] if off_reason else []
    return tuple(off_flagged)

def velocity_bursts(rows: Sequence[object], *, threshold: int,
                    window_minutes: int = 60) -> tuple[Burst, ...]:
    _refuse(not _positive(threshold, 1), "velocity_threshold_invalid", f"threshold {threshold!r}")
    _refuse(not _positive(window_minutes, 1), "velocity_window_invalid",
            f"window {window_minutes!r}")
    window = timedelta(minutes=window_minutes)
    ordered = sorted(_rows(rows), key=lambda r: (r.actor, r.at, r.row_id))
    velocity_bursts: list[Burst] = []
    for velocity_actor, velocity_group in groupby(ordered, key=lambda r: r.actor):
        mine = list(velocity_group)
        start = 0
        while start < len(mine):
            velocity_end = start
            while velocity_end < len(mine) and mine[velocity_end].at < mine[start].at + window:
                velocity_end += 1
            if velocity_end - start > threshold:
                velocity_bursts.append(Burst(velocity_actor, mine[start].at.isoformat(),
                                    tuple(r.row_id for r in mine[start:velocity_end])))
            start = velocity_end if velocity_end - start > threshold else start + 1
    return tuple(velocity_bursts)

def entity_history(rows: Sequence[object], entity: str,
                   entity_id: int) -> tuple[HistoryEntry, ...]:
    entity = _text(entity, "history_entity_blank", "entity")
    _refuse(not _positive(entity_id, 1), "history_entity_id_invalid", f"entity_id {entity_id!r}")
    entity_entries: list[HistoryEntry] = []
    entity_current: str | None = None
    entity_mine = (r for r in _rows(rows) if r.entity == entity and r.entity_id == entity_id)
    for row in entity_mine:
        note = row.detail.get("reason")
        entity_reason = note.strip() if isinstance(note, str) and note.strip() else None
        entity_before, after, entity_continuous = entity_current, entity_current, True
        if row.action == "create":
            status = row.detail.get("status")
            entity_before, entity_continuous = None, entity_current is None
            after = _text(status, "audit_create_detail", "status") if status is not None else None
            entity_current = after if after is not None else entity_current
        elif row.action == "transition":
            entity_target, origin = row.detail.get("to"), row.detail.get("from")
            _refuse(origin is not None and (not isinstance(origin, str) or not origin.strip()),
                    "audit_transition_detail", f"from {origin!r}")
            entity_before = origin.strip() if isinstance(origin, str) else entity_current
            after = _text(entity_target, "audit_transition_detail", "to")
            entity_continuous = entity_current is None or entity_before == entity_current
            entity_current = after
        entity_entries.append(HistoryEntry(row.row_id, row.at.isoformat(), row.action,
                                    entity_before, after, entity_reason, entity_continuous))
    return tuple(entity_entries)

def chain_gaps(rows: Sequence[object], *, genesis: str = "0" * 64) -> ChainReport:
    _refuse(not isinstance(genesis, str) or not genesis.strip(), "chain_genesis_bad", "blank")
    chain_ordered = sorted(_rows(rows), key=lambda row: row.row_id)
    by_digest: dict[str, list[int]] = {}
    for row in chain_ordered:
        by_digest.setdefault(row.digest, []).append(row.row_id)
    duplicates = tuple((d, tuple(ids)) for d, ids in sorted(by_digest.items()) if len(ids) > 1)
    gaps: list[ChainGap] = []
    chain_seen_prev: set[str] = set()
    for chain_position, row in enumerate(chain_ordered):
        expected = genesis if chain_position == 0 else chain_ordered[chain_position - 1].digest
        kinds = [kind for kind, chain_bad in (
            ("genesis_mismatch", chain_position == 0 and row.prev_hash != genesis),
            ("broken_link", chain_position > 0 and row.prev_hash != expected),
            ("missing_link", row.prev_hash != genesis and row.prev_hash not in by_digest),
            ("duplicate_link", row.prev_hash in chain_seen_prev)) if chain_bad]
        gaps.extend(ChainGap(row.row_id, kind, expected, row.prev_hash) for kind in sorted(kinds))
        chain_seen_prev.add(row.prev_hash)
    return ChainReport(not gaps and not duplicates, tuple(gaps), duplicates,
                       chain_ordered[-1].digest if chain_ordered else None)
