"""Audit-trail report: pure audit analytics over the stored log.

The hash chain is always judged over the whole log -- filtering by
actor first would manufacture gaps -- while activity, reversals,
bursts and off-hours honour the actor filter.  Chain verification
recomputes every digest through the store, so link gaps (analytics)
and content tampering (store) are reported side by side.
"""

from __future__ import annotations

from seasonline.audit_analytics import (
    activity_summary,
    chain_gaps,
    off_hours,
    reversal_patterns,
    velocity_bursts,
)
from seasonline.repository import Repository
from seasonline.store import GENESIS_HASH
from seasonline.timeutil import parse_time


def _pairs(pairs: tuple[tuple[str, int], ...]) -> list[list[object]]:
    return [[name, count] for name, count in pairs]


def audit_trail_report(repo: Repository, *, actor: str | None = None,
                       reversal_window_minutes: int = 1440,
                       burst_threshold: int = 50,
                       burst_window_minutes: int = 60,
                       day_start: str = "07:00", day_end: str = "19:00",
                       workdays: tuple[int, ...] = (0, 1, 2, 3, 4)
                       ) -> dict[str, object]:
    """Summarise the audit log, optionally for one actor's activity.

    Reversals pair a create with a same-actor void/cancel/reverse
    (or transition into such a state) inside the window; bursts flag
    more than ``burst_threshold`` rows by one actor inside the burst
    window; off-hours uses each row's stored wall time against the
    explicit working window.  An unknown actor is an empty activity
    report, not a refusal -- the chain verdict still covers everyone.
    """
    rows = [dict(row) for row in repo.store.query(
        "SELECT id, at, actor, action, entity, entity_id, detail,"
        " prev_hash, hash FROM audit_log ORDER BY id")]
    mine = [row for row in rows
            if actor is None or row["actor"] == actor]
    summary = activity_summary(mine)
    chain = chain_gaps(rows, genesis=GENESIS_HASH)
    verified_ok, verified_rows, verified_head = (
        repo.store.verify_audit_chain())
    return {
        "actor": actor, "total_rows": len(rows),
        "row_count": len(mine),
        "chain": {"ok": chain.ok, "head_hash": chain.head_hash,
                  "gaps": [{"audit_id": gap.audit_id, "kind": gap.kind,
                            "expected_prev": gap.expected_prev,
                            "actual_prev": gap.actual_prev}
                           for gap in chain.gaps],
                  "duplicate_hashes": [
                      {"hash": digest, "audit_ids": list(ids)}
                      for digest, ids in chain.duplicate_hashes],
                  "verified_ok": verified_ok,
                  "verified_rows": verified_rows,
                  "verified_head": verified_head},
        "summary": {"by_actor": _pairs(summary.by_actor),
                    "by_action": _pairs(summary.by_action),
                    "by_entity": _pairs(summary.by_entity),
                    "by_day": _pairs(summary.by_day)},
        "reversals": [{"entity": reversal.entity,
                       "entity_id": reversal.entity_id,
                       "actor": reversal.actor,
                       "create_id": reversal.create_id,
                       "reversal_id": reversal.reversal_id,
                       "kind": reversal.kind,
                       "elapsed_seconds": reversal.elapsed_seconds}
                      for reversal in reversal_patterns(
                          mine, window_minutes=reversal_window_minutes)],
        "bursts": [{"actor": burst.actor,
                    "window_start": burst.window_start,
                    "audit_ids": list(burst.audit_ids)}
                   for burst in velocity_bursts(
                       mine, threshold=burst_threshold,
                       window_minutes=burst_window_minutes)],
        "off_hours": [{"audit_id": flagged.audit_id,
                       "actor": flagged.actor, "reason": flagged.reason}
                      for flagged in off_hours(
                          mine, day_start=parse_time(day_start),
                          day_end=parse_time(day_end),
                          workdays=workdays)],
    }
