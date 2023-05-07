"""Compliance: document expiry and player medical clearances.

Document status is derived from its expiry date at an explicit ``as_of``:
valid, expiring inside the warning window, or expired.  The refresh sweep
records that derivation as audited transitions; superseded documents are
history and never touched.  A new medical clearance supersedes the player's
previous valid one in the same transaction, so exactly one clearance is
ever current.
"""

from __future__ import annotations

from datetime import timedelta

from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date

DEFAULT_WARN_DAYS = 30


def document_status_on(expires_on: str | None, *, as_of: str,
                       warn_days: int = DEFAULT_WARN_DAYS) -> str:
    """Pure status derivation; documents without expiry stay valid."""
    if expires_on is None:
        return "valid"
    expiry = parse_date(expires_on, field="expires_on")
    current = parse_date(as_of, field="as_of")
    if expiry < current:
        return "expired"
    if expiry <= current + timedelta(days=warn_days):
        return "expiring"
    return "valid"


def refresh_documents(
    repo: Repository, *, as_of: str, actor: str, at: str,
    warn_days: int = DEFAULT_WARN_DAYS,
) -> dict[str, int]:
    """Sweep document statuses to their derived value at ``as_of``."""
    parse_date(as_of, field="as_of")
    if warn_days < 0:
        raise InputError("warn_days", "warning window must not be negative")
    counts = {"expiring": 0, "expired": 0, "valid": 0, "unchanged": 0}
    with repo.store.transaction():
        documents = repo.store.query(
            "SELECT id, status, expires_on FROM documents"
            " WHERE status != 'superseded' AND expires_on IS NOT NULL"
            " ORDER BY id"
        )
        for document in documents:
            target = document_status_on(
                str(document["expires_on"]), as_of=as_of, warn_days=warn_days
            )
            if target == document["status"]:
                counts["unchanged"] += 1
                continue
            repo.transition(
                "document", int(document["id"]), target,
                actor=actor, at=at, reason=f"expiry sweep {as_of}",
                domain=True,
            )
            counts[target] += 1
    return counts


def record_clearance(
    repo: Repository, *, player_id: int, cleared_on: str, expires_on: str,
    actor: str, at: str, provider: str = "", clearance_type: str = "full",
    restrictions: str = "",
) -> Row:
    cleared = parse_date(cleared_on, field="cleared_on")
    expires = parse_date(expires_on, field="expires_on")
    if expires <= cleared:
        raise InputError(
            "clearance_window", "clearance must expire after it is issued"
        )
    if clearance_type == "restricted" and not restrictions.strip():
        raise InputError(
            "clearance_restrictions",
            "a restricted clearance must state its restrictions",
        )
    with repo.store.transaction():
        repo.get("player", player_id)
        previous = repo.list_rows(
            "medical-clearance", status="valid",
            filters={"player_id": player_id},
        )
        for old in previous:
            repo.transition(
                "medical-clearance", int(old["id"]), "expired",
                actor=actor, at=at, reason="superseded by new clearance",
                domain=True,
            )
        return repo.create(
            "medical-clearance",
            {
                "player_id": player_id, "cleared_on": cleared_on,
                "expires_on": expires_on, "provider": provider or None,
                "clearance_type": clearance_type,
                "restrictions": restrictions or None,
            },
            actor=actor, at=at, status="valid",
        )


def clearance_on(repo: Repository, player_id: int, *, on: str) -> Row | None:
    """The valid clearance covering ``on``, if any."""
    parse_date(on, field="on")
    return repo.store.query_one(
        "SELECT * FROM medical_clearances WHERE player_id = ?"
        " AND status = 'valid' AND cleared_on <= ? AND expires_on >= ?"
        " ORDER BY cleared_on DESC LIMIT 1",
        (player_id, on, on),
    )


def players_without_clearance(
    repo: Repository, *, season_id: int, as_of: str
) -> list[Row]:
    """Approved players in a season with no clearance covering ``as_of``."""
    parse_date(as_of, field="as_of")
    return repo.store.query(
        "SELECT p.id AS player_id, p.full_name, t.name AS team"
        " FROM registrations r"
        " JOIN players p ON p.id = r.player_id"
        " JOIN teams t ON t.id = r.team_id"
        " WHERE r.season_id = ? AND r.status = 'approved'"
        " AND NOT EXISTS ("
        "   SELECT 1 FROM medical_clearances m"
        "   WHERE m.player_id = p.id AND m.status = 'valid'"
        "   AND m.cleared_on <= ? AND m.expires_on >= ?)"
        " ORDER BY t.name, p.full_name",
        (season_id, as_of, as_of),
    )


def revoke_clearance(
    repo: Repository, clearance_id: int, *, actor: str, at: str, reason: str
) -> Row:
    if not reason.strip():
        raise InputError("reason_required", "revoking needs a reason")
    with repo.store.transaction():
        clearance = repo.get("medical-clearance", clearance_id)
        if clearance["status"] != "valid":
            raise RefusalError(
                "clearance_not_valid", f"clearance is {clearance['status']}"
            )
        return repo.transition(
            "medical-clearance", clearance_id, "revoked",
            actor=actor, at=at, reason=reason, domain=True,
        )
