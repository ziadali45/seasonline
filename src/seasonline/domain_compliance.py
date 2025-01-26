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

from seasonline.errors import InputError, require_status
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    APPROVED_SEASON_REGISTRATIONS,
    COVERING_CLEARANCE_EXISTS,
    REGISTRATION_PLAYER_NAME_JOIN,
    REGISTRATION_TEAM_JOIN,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

DEFAULT_WARN_DAYS = 30


def document_status_on(expires_on: str | None, *, as_of: str,
                       warn_days: int = DEFAULT_WARN_DAYS) -> str:
    """Pure status derivation; documents without expiry stay valid."""
    if expires_on is None:
        return "valid"
    document_expiry = parse_date(expires_on, field="expires_on")
    document_current = parse_date(as_of, field="as_of")
    if document_expiry < document_current:
        return "expired"
    if document_expiry <= document_current + timedelta(days=warn_days):
        return "expiring"
    return "valid"


@atomic("refresh_documents", as_of=True)
def refresh_documents(
    repo: Repository, *, as_of: str, actor: str, at: str,
    warn_days: int = DEFAULT_WARN_DAYS,) -> dict[str, int]:
    """Sweep document statuses to their derived value at ``as_of``."""
    refresh_sweep_on = parse_date(as_of, field="as_of").isoformat()
    if warn_days < 0:
        raise InputError("warn_days", "warning window must not be negative")
    refresh_counts = {"expiring": 0, "expired": 0, "valid": 0, "unchanged": 0}
    refresh_documents = repo.store.query( "SELECT id, status, expires_on FROM documents"
        " WHERE status != 'superseded' AND expires_on IS NOT NULL"
        " ORDER BY id" )
    for document in refresh_documents:
        refresh_target = document_status_on(
            str(document["expires_on"]), as_of=refresh_sweep_on, warn_days=warn_days )
        if refresh_target == document["status"]:
            refresh_counts["unchanged"] += 1
        if refresh_target != document["status"]:
            repo.domain_transition("document", int(document["id"]), refresh_target, actor, at,
                reason=f"expiry sweep {refresh_sweep_on}")
            refresh_counts[refresh_target] += 1
    return refresh_counts


@atomic("record_clearance")
def record_clearance(
    repo: Repository, *, player_id: int, cleared_on: str, expires_on: str,
    actor: str, at: str, provider: str = "", clearance_type: str = "full",
    restrictions: str = "",) -> Row:
    record_cleared = parse_date(cleared_on, field="cleared_on")
    record_expires = parse_date(expires_on, field="expires_on")
    if record_expires <= record_cleared:
        raise InputError("clearance_window", "clearance must expire after it is issued" )
    if clearance_type == "restricted" and not restrictions.strip():
        raise InputError("clearance_restrictions",
            "a restricted clearance must state its restrictions", )
    repo.get("player", player_id)
    record_previous = repo.list_rows( "medical-clearance", status="valid",
        filters={"player_id": player_id}, )
    for record_old in record_previous:
        repo.domain_transition("medical-clearance", int(record_old["id"]), "expired", actor, at,
            reason="superseded by new clearance", )
    return repo.create("medical-clearance", {"player_id": player_id, "cleared_on": cleared_on,
            "expires_on": expires_on, "provider": provider or None,
            "clearance_type": clearance_type, "restrictions": restrictions or None,},
        actor=actor, at=at, status="valid", )


def clearance_on(repo: Repository, player_id: int, *, on: str) -> Row | None:
    """The valid clearance covering ``on``, if any."""
    covering_day = parse_date(on, field="on").isoformat()
    return repo.store.query_one( "SELECT * FROM medical_clearances WHERE player_id = ?"
        " AND status = 'valid' AND cleared_on <= ? AND expires_on >= ?"
        " ORDER BY cleared_on DESC LIMIT 1", (player_id, covering_day, covering_day),
    )


def players_without_clearance(
    repo: Repository, *, season_id: int, as_of: str) -> list[Row]:
    """Approved players in a season with no clearance covering ``as_of``."""
    players_covering_on = parse_date(as_of, field="as_of").isoformat()
    return repo.store.query("SELECT p.id AS player_id, p.full_name, t.name AS team"
        " FROM registrations r"
        + REGISTRATION_PLAYER_NAME_JOIN + REGISTRATION_TEAM_JOIN + APPROVED_SEASON_REGISTRATIONS +
        " AND " + COVERING_CLEARANCE_EXISTS + " ORDER BY t.name, p.full_name",
        (season_id, players_covering_on, players_covering_on), )


@atomic("revoke_clearance")
def revoke_clearance(
    repo: Repository, clearance_id: int, *, actor: str, at: str, reason: str) -> Row:
    if not reason.strip():
        raise InputError("reason_required", "revoking needs a reason")
    revoke_clearance = repo.get("medical-clearance", clearance_id)
    require_status(revoke_clearance, ("valid",), "clearance_not_valid", "clearance")
    return repo.domain_transition("medical-clearance", clearance_id, "revoked", actor, at,
        reason=reason, )
