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

from seasonline import domain_integrity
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
