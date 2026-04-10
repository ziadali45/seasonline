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
from seasonline.errors import InputError, refuse_input_if
from seasonline.money import basis_points_of
from seasonline.repository import Repository
from seasonline.sql_shapes import AUDIT_SELECT


def audit_trail(repo: Repository, *, actor_name: str | None = None,
                reversal_window_minutes: int = 1440,
                burst_threshold: int = 50, burst_window_minutes: int = 60,
                day_start: str = "07:00", day_end: str = "19:00") -> dict[str, Any]:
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
    audit_trail: dict[str, Any] = trail_report.audit_trail_report(
        repo, actor=actor_name, reversal_window_minutes=reversal_window_minutes,
        burst_threshold=burst_threshold, burst_window_minutes=burst_window_minutes,
        day_start=day_start, day_end=day_end)
    audit_trail["parameters"] = {
        "actor": actor_name, "reversal_window_minutes": reversal_window_minutes,
        "burst_threshold": burst_threshold, "burst_window_minutes": burst_window_minutes,
        "day_start": day_start, "day_end": day_end}
    audit_trail["clean"] = bool(audit_trail["chain"]["ok"]
                           and audit_trail["chain"]["verified_ok"]
                           and not audit_trail["reversals"]
                           and not audit_trail["bursts"])
    return audit_trail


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

    refuse_input_if(from_id < 1, "audit_segment_range", f"from_id {from_id} below one")
    refuse_input_if(to_id < from_id, "audit_segment_range",
                    f"to_id {to_id} before from_id {from_id}")
    audit_anchor = repo.store.query_one(
        "SELECT hash FROM audit_log WHERE id < ? ORDER BY id DESC LIMIT 1", (from_id,))
    prev = str(audit_anchor["hash"]) if audit_anchor else GENESIS_HASH
    audit_segment_rows = repo.store.query(
        "SELECT * FROM audit_log WHERE id BETWEEN ? AND ? ORDER BY id", (from_id, to_id))
    audit_present = {int(row["id"]) for row in audit_segment_rows}
    missing = [audit_row_id for audit_row_id in range(from_id, to_id + 1)
               if audit_row_id not in audit_present]
    broken: list[dict[str, Any]] = []
    for row in audit_segment_rows:
        try:
            audit_detail = json.loads(str(row["detail"]))
        except json.JSONDecodeError:
            audit_detail = None
        audit_expected = Store.audit_digest(
            at=str(row["at"]), actor=str(row["actor"]),
            action=str(row["action"]), entity=str(row["entity"]), entity_id=row["entity_id"],
            detail=audit_detail, prev=prev) if audit_detail is not None else ""
        if row["prev_hash"] != prev or audit_expected != row["hash"]:
            broken.append({"audit_id": int(row["id"]), "prev_matches": row["prev_hash"] == prev,
                           "digest_matches": audit_expected == row["hash"]})
        prev = str(row["hash"])
    return {"from_id": from_id, "to_id": to_id, "rows": len(audit_segment_rows),
            "missing_ids": missing, "broken": broken, "ok": not missing and not broken,
            "anchor_hash": str(audit_anchor["hash"]) if audit_anchor else GENESIS_HASH,
            "head_hash": prev if audit_segment_rows else None, "actors": dict(sorted(Counter(
                str(row["actor"]) for row in audit_segment_rows).items())),
            "actions": dict(sorted(Counter(
                str(row["action"]) for row in audit_segment_rows).items()))}


def audit_entity(repo: Repository, *, entity: str, entity_id: int) -> dict[str, Any]:
    """One row's audited history with status continuity judged.

    Entries replay create/transition detail in log order; a transition
    whose recorded origin disagrees with the previous entry's outcome
    is flagged discontinuous, which is how a hand-edited status shows
    up even when the hash chain itself was recomputed.  An entity with
    no audit rows is an empty history, not a refusal -- the current
    row (when it exists) is reported beside it either way.
    """
    from seasonline.audit_analytics import entity_history
    from seasonline.specs import all_entities

    refuse_input_if(entity not in {audit_spec.name for audit_spec in all_entities()},
                    "audit_entity_unknown", f"unknown entity: {entity}")
    refuse_input_if(entity_id < 1, "audit_entity_id", f"entity_id {entity_id} below one")
    audit_history_rows = repo.store.query(
        AUDIT_SELECT + " WHERE entity = ? AND entity_id = ? ORDER BY id", (entity, entity_id))
    audit_entries = entity_history(audit_history_rows, entity, entity_id)
    audit_current = repo.find(entity, entity_id)
    return {"entity": entity, "entity_id": entity_id, "exists": audit_current is not None,
            "current_status": audit_current["status"] if audit_current else None,
            "entries": [{"audit_id": entry.audit_id, "at": entry.at, "action": entry.action,
                         "status_before": entry.status_before, "status_after": entry.status_after,
                         "reason": entry.reason, "continuous": entry.continuous}
                        for entry in audit_entries], "entry_count": len(audit_entries),
            "continuous": all(entry.continuous for entry in audit_entries),
            "actors": sorted({str(audit_row["actor"]) for audit_row in audit_history_rows})}


_ACTIVITY_GROUPINGS = {"entity": "entity", "action": "action", "day": "substr(at, 1, 10)"}


def _activity_counts(repo: Repository, actor_name: str, grouping: str) -> dict[str, int]:
    """Counts grouped by one allowlisted audit grouping for one actor.

    The grouping key is looked up in a closed table; a caller cannot
    smuggle SQL text through it, only choose a declared grouping.
    """
    activity_expression = _ACTIVITY_GROUPINGS.get(grouping)
    if activity_expression is None:
        raise InputError("audit_grouping", f"unknown audit grouping {grouping!r}")
    grouped = repo.store.query(
        f"SELECT {activity_expression} AS label, COUNT(*) AS n FROM audit_log"
        " WHERE actor = ? GROUP BY label ORDER BY n DESC, label", (actor_name,))
    return {str(activity_entry["label"]): int(activity_entry["n"]) for activity_entry in grouped}


def actor_activity(repo: Repository, actor_name: str) -> dict[str, Any]:
    """One actor's footprint in the log, with whole-log share.

    Counts by action, entity and day come from set-based aggregates;
    the share is basis points floored from exact counts returned
    beside it.  An actor with no rows is an explicit empty footprint,
    not a refusal -- only a blank name is unusable input.  This is a
    library view for embedding; the trail verb remains the operator
    surface for bursts and reversals.
    """
    refuse_input_if(not actor_name.strip(), "audit_actor_blank", "actor name must not be blank")
    activity_totals = repo.store.query_one(
        "SELECT COUNT(*) AS actor_rows, MIN(id) AS first_id, MAX(id) AS last_id,"
        " MIN(at) AS first_at, MAX(at) AS last_at FROM audit_log WHERE actor = ?",
        (actor_name,)) or {}
    actor_whole_log = repo.store.scalar_int("SELECT COUNT(*) FROM audit_log")
    actor_rows = int(activity_totals.get("actor_rows") or 0)
    by_entity = _activity_counts(repo, actor_name, "entity")
    return {"actor": actor_name, "rows": actor_rows, "whole_log_rows": actor_whole_log,
            "share_basis_points": basis_points_of(actor_rows, actor_whole_log),
            "first_audit_id": activity_totals.get("first_id"),
            "last_audit_id": activity_totals.get("last_id"),
            "first_at": activity_totals.get("first_at"), "last_at": activity_totals.get("last_at"),
            "by_action": _activity_counts(repo, actor_name, "action"), "by_entity": by_entity,
            "entities_touched": len(by_entity), "by_day": _activity_counts(repo, actor_name, "day")}


def chain_head(repo: Repository, *, tail: int = 100) -> dict[str, Any]:
    """The audit chain's head, with its tail segment re-verified.

    Whole-chain verification answers "is the log intact"; this view
    additionally names the head row an operator would quote in a
    handover -- id, hash, actor, action, timestamp -- and proves the
    last ``tail`` links segment by segment, so a quoted head can be
    checked against a backup or archive without replaying the log.
    An empty log reports the genesis hash with no head row.
    """
    from seasonline.store import GENESIS_HASH

    refuse_input_if(tail < 1, "audit_tail", f"tail {tail} below one")
    chain_log_rows = repo.store.scalar_int("SELECT COUNT(*) FROM audit_log")
    chain_head_row = repo.store.query_one(
        "SELECT id, at, actor, action, entity, entity_id, hash"
        " FROM audit_log ORDER BY id DESC LIMIT 1")
    chain_ok, verified_rows, verified_head = repo.store.verify_audit_chain()
    chain_tail_from = max(1, chain_log_rows - tail + 1) if chain_log_rows else 1
    chain_tail_segment = (audit_segment(repo, from_id=chain_tail_from, to_id=chain_log_rows)
                    if chain_log_rows else None)
    return {"rows": chain_log_rows, "genesis_hash": GENESIS_HASH,
            "head": ({"audit_id": int(chain_head_row["id"]), "at": chain_head_row["at"],
                      "actor": chain_head_row["actor"], "action": chain_head_row["action"],
                      "entity": chain_head_row["entity"], "entity_id": chain_head_row["entity_id"],
                      "hash": chain_head_row["hash"]} if chain_head_row else None),
            "head_hash": chain_head_row["hash"] if chain_head_row else GENESIS_HASH,
            "chain_ok": chain_ok, "verified_rows": verified_rows, "verified_head": verified_head,
            "tail_from_id": chain_tail_from if chain_log_rows else None,
            "tail_ok": chain_tail_segment["ok"] if chain_tail_segment else True,
            "tail_rows": chain_tail_segment["rows"] if chain_tail_segment else 0}
