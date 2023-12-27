"""Audit-trail views bound to the stored log: trail, segment, entity.

The pure analytics in ``audit_analytics`` judge plain rows; these views
read the stored log once, in id order, and render verdicts an operator
can act on.  The chain is always judged over the whole log -- a
filtered segment can prove its own links, but only the whole chain
proves nothing was removed before it.
"""

from __future__ import annotations

from typing import Any

from seasonline import trail_report
from seasonline.errors import refuse_input_if
from seasonline.repository import Repository


def audit_trail(repo: Repository, *, actor_name: str | None = None,
                reversal_window_minutes: int = 1440,
                burst_threshold: int = 50, burst_window_minutes: int = 60,
                day_start: str = "07:00", day_end: str = "19:00"
                ) -> dict[str, Any]:
    """Trail analytics with operator-facing parameter validation.

    Thresholds must be positive and the working window a real
    start-before-end pair; malformed values refuse typed instead of
    producing an empty report that looks like a quiet log.
    """
    refuse_input_if(reversal_window_minutes < 0, "audit_window",
                    f"reversal window {reversal_window_minutes} below zero")
    refuse_input_if(burst_threshold < 1, "audit_threshold",
                    f"burst threshold {burst_threshold} below one")
    refuse_input_if(burst_window_minutes < 1, "audit_window",
                    f"burst window {burst_window_minutes} below one minute")
    report = trail_report.audit_trail_report(
        repo, actor=actor_name,
        reversal_window_minutes=reversal_window_minutes,
        burst_threshold=burst_threshold,
        burst_window_minutes=burst_window_minutes,
        day_start=day_start, day_end=day_end)
    report["parameters"] = {
        "actor": actor_name,
        "reversal_window_minutes": reversal_window_minutes,
        "burst_threshold": burst_threshold,
        "burst_window_minutes": burst_window_minutes,
        "day_start": day_start, "day_end": day_end}
    report["clean"] = bool(report["chain"]["ok"]
                           and report["chain"]["verified_ok"]
                           and not report["reversals"]
                           and not report["bursts"])
    return report


def audit_segment(repo: Repository, *, from_id: int, to_id: int) -> dict[str, Any]:
    """Verify one contiguous segment of the audit chain, link by link.

    The segment anchors on the hash of the row before ``from_id``
    (genesis at the start of the log), recomputes every digest with
    the store's one recipe, and names missing ids inside the range.
    A segment can prove its own links; only ``audit verify`` over the
    whole log proves nothing before the segment was removed.
    """
    import json
    from collections import Counter

    from seasonline.store import GENESIS_HASH, Store

    refuse_input_if(from_id < 1, "audit_segment_range",
                    f"from_id {from_id} below one")
    refuse_input_if(to_id < from_id, "audit_segment_range",
                    f"to_id {to_id} before from_id {from_id}")
    anchor = repo.store.query_one(
        "SELECT hash FROM audit_log WHERE id < ? ORDER BY id DESC LIMIT 1",
        (from_id,))
    prev = str(anchor["hash"]) if anchor else GENESIS_HASH
    rows = repo.store.query(
        "SELECT * FROM audit_log WHERE id BETWEEN ? AND ? ORDER BY id",
        (from_id, to_id))
    present = {int(row["id"]) for row in rows}
    missing = [row_id for row_id in range(from_id, to_id + 1)
               if row_id not in present]
    broken: list[dict[str, Any]] = []
    for row in rows:
        expected = Store.audit_digest(
            at=str(row["at"]), actor=str(row["actor"]),
            action=str(row["action"]), entity=str(row["entity"]),
            entity_id=row["entity_id"],
            detail=json.loads(str(row["detail"])), prev=prev)
        if row["prev_hash"] != prev or expected != row["hash"]:
            broken.append({"audit_id": int(row["id"]),
                           "prev_matches": row["prev_hash"] == prev,
                           "digest_matches": expected == row["hash"]})
        prev = str(row["hash"])
    return {"from_id": from_id, "to_id": to_id, "rows": len(rows),
            "missing_ids": missing, "broken": broken,
            "ok": not missing and not broken,
            "anchor_hash": str(anchor["hash"]) if anchor else GENESIS_HASH,
            "head_hash": prev if rows else None,
            "actors": dict(sorted(Counter(
                str(row["actor"]) for row in rows).items())),
            "actions": dict(sorted(Counter(
                str(row["action"]) for row in rows).items()))}
