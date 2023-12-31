"""Integrity proofs: why a check verdict should be believed.

``integrity check`` reports counts; a proof additionally names the
exact query behind each count (by fingerprint), the tables it reads,
and whether the verdict is clean, so a failing check can be reproduced
by hand and a passing one cannot quietly be a different query than the
operator thinks ran.  Repair proofs preview the derived-total repair
grouped by entity row, without writing.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from seasonline import domain_integrity, reconciliation
from seasonline.errors import InputError
from seasonline.repository import Repository

_TABLE_REF = re.compile(r"\b(?:FROM|JOIN)\s+([a-z_]+)", re.IGNORECASE)


def _proof_row(check: domain_integrity.Check, violations: int) -> dict[str, Any]:
    return {"check": check.name, "description": check.description,
            "violations": violations, "clean": violations == 0,
            "sql_sha256": hashlib.sha256(check.sql.encode()).hexdigest(),
            "tables": sorted(set(_TABLE_REF.findall(check.sql)))}


def check_proof(repo: Repository, *, check: str | None = None) -> dict[str, Any]:
    """Proof for one named check, or every check when unnamed."""
    counts = {str(row["check"]): int(str(row["violations"]))
              for row in domain_integrity.run_checks(repo)}
    selected = [item for item in domain_integrity.CHECKS
                if check is None or item.name == check]
    if check is not None and not selected:
        raise InputError("integrity_check_unknown",
                         f"unknown check {check!r}; known: "
                         f"{[item.name for item in domain_integrity.CHECKS]}")
    proofs = [_proof_row(item, counts[item.name]) for item in selected]
    failing = [proof["check"] for proof in proofs if not proof["clean"]]
    return {"checks": proofs, "check_count": len(proofs),
            "failing": failing, "violations": sum(
                int(proof["violations"]) for proof in proofs),
            "clean": not failing}


def repair_proof(repo: Repository) -> dict[str, Any]:
    """Preview the derived-total repair, grouped, writing nothing.

    Drift rows group by entity row with stored/computed/delta per
    field -- exactly the writes ``integrity reconcile --repair``
    would make, in the order it would make them -- plus the totals
    that have no source of truth and therefore cannot be repaired.
    A clean store proofs as zero writes, not as an error.
    """
    drift = reconciliation.derived_drift(repo)
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for row in drift:
        key = (str(row["entity"]), int(str(row["entity_id"])))
        grouped.setdefault(key, []).append(
            {"field": row["field"], "stored": row["stored"],
             "computed": row["computed"], "delta": row["delta"]})
    writes = [{"entity": entity, "entity_id": entity_id,
               "fields": sorted(fields, key=lambda item: str(item["field"]))}
              for (entity, entity_id), fields in sorted(grouped.items())]
    return {"drift_rows": len(drift), "entity_rows": len(writes),
            "writes": writes, "clean": not drift,
            "entities_touched": sorted({entity for entity, _ in grouped}),
            "unreconciled": list(reconciliation.UNRECONCILED),
            "repair_verb": "integrity reconcile --repair"}
