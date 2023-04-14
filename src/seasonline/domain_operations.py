"""Operations: communications, transfers, waitlist offers.

Sending a communication resolves its audience to a recipient count at send
time (stored as derived evidence of who it went to).  A completed transfer
releases the old registration and opens a pending one at the new team inside
one transaction -- a player is never registered nowhere or in two places.
Waitlist offers expire by explicit date; accepting creates the team shell
only when a division place is actually free.
"""

from __future__ import annotations

from datetime import timedelta

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date


# One row per audience: (SQL, parameter field or None).  Adding an audience
# is a data row here, not another branch in the counting code.
_AUDIENCE_QUERIES = {
    "all-teams": (
        "SELECT COUNT(*) FROM teams WHERE status = 'active'"
        " AND contact_email IS NOT NULL", None),
    "division": (
        "SELECT COUNT(*) FROM teams WHERE division_id = ?"
        " AND status = 'active' AND contact_email IS NOT NULL", "division_id"),
    "team": (
        "SELECT COUNT(*) FROM teams WHERE id = ?"
        " AND contact_email IS NOT NULL", "team_id"),
    "officials": (
        "SELECT COUNT(*) FROM officials WHERE status = 'active'"
        " AND email IS NOT NULL", None),
    "players": (
        "SELECT COUNT(DISTINCT p.id) FROM players p"
        " JOIN registrations r ON r.player_id = p.id AND r.status = 'approved'"
        " WHERE p.email IS NOT NULL", None),
}


def audience_count(repo: Repository, communication: Row) -> int:
    sql, param_field = _AUDIENCE_QUERIES[str(communication["audience"])]
    params = () if param_field is None else (communication[param_field],)
    return int(repo.store.scalar(sql, params) or 0)


def send_communication(
    repo: Repository, communication_id: int, *, sent_on: str, actor: str, at: str
) -> Row:
    parse_date(sent_on, field="sent_on")
    with repo.store.transaction():
        comm = repo.get("communication", communication_id)
        if comm["status"] not in ("draft", "scheduled"):
            raise RefusalError("communication_not_sendable", f"communication is {comm['status']}")
        if comm["audience"] == "division" and comm["division_id"] is None:
            raise InputError("audience_division", "division audience needs a division")
        if comm["audience"] == "team" and comm["team_id"] is None:
            raise InputError("audience_team", "team audience needs a team")
        recipients = audience_count(repo, comm)
        if recipients == 0:
            raise RefusalError("audience_empty", "audience resolves to zero recipients")
        repo.update("communication", communication_id, {"sent_on": sent_on},
                    actor=actor, at=at)
        repo.set_derived("communication", communication_id,
                         {"recipients": recipients}, at=at)
        return repo.transition("communication", communication_id, "sent",
                               actor=actor, at=at, domain=True)


def request_transfer(
    repo: Repository, *, player_id: int, to_team_id: int, requested_on: str,
    actor: str, at: str, fee_cents: int = 0, reason: str = "",
) -> Row:
    parse_date(requested_on, field="requested_on")
    with repo.store.transaction():
        current = repo.store.query_one(
            "SELECT * FROM registrations WHERE player_id = ? AND status = 'approved'"
            " ORDER BY id DESC LIMIT 1",
            (player_id,),
        )
        if current is None:
            raise RefusalError("transfer_no_registration",
                               "player has no approved registration to transfer from")
        if int(current["team_id"]) == to_team_id:
            raise RefusalError("transfer_same_team", "player already plays for that team")
        open_transfer = repo.store.query_one(
            "SELECT id FROM transfers WHERE player_id = ?"
            " AND status IN ('requested','approved')",
            (player_id,),
        )
        if open_transfer is not None:
            raise RefusalError("transfer_open", "a transfer is already open for this player")
        return repo.create(
            "transfer",
            {
                "player_id": player_id, "from_team_id": int(current["team_id"]),
                "to_team_id": to_team_id, "season_id": int(current["season_id"]),
                "requested_on": requested_on, "fee_cents": fee_cents,
                "reason": reason or None,
            },
            actor=actor, at=at, status="requested",
        )


def decide_transfer(
    repo: Repository, transfer_id: int, *, approve: bool, actor: str, at: str,
    effective_on: str | None = None, reason: str = "",
) -> dict[str, object]:
    with repo.store.transaction():
        transfer = repo.get("transfer", transfer_id)
        if transfer["status"] not in ("requested", "approved"):
            raise RefusalError("transfer_not_open", f"transfer is {transfer['status']}")
        if not approve:
            require_reason(reason)
            updated = repo.transition("transfer", transfer_id, "rejected",
                                      actor=actor, at=at, reason=reason, domain=True)
            return {"transfer": updated, "registration": None}
        effective = effective_on or str(transfer["requested_on"])
        parse_date(effective, field="effective_on")
        current = repo.store.query_one(
            "SELECT * FROM registrations WHERE player_id = ? AND team_id = ?"
            " AND season_id = ? AND status = 'approved'",
            (int(transfer["player_id"]), int(transfer["from_team_id"]),
             int(transfer["season_id"])),
        )
        if current is None:
            raise RefusalError("transfer_source_gone",
                               "source registration is no longer approved")
        repo.transition("registration", int(current["id"]), "transferred",
                        actor=actor, at=at, reason=f"transfer {transfer_id}", domain=True)
        registration = repo.create(
            "registration",
            {
                "player_id": int(transfer["player_id"]),
                "team_id": int(transfer["to_team_id"]),
                "season_id": int(transfer["season_id"]),
                "registered_on": effective, "eligible_from": effective,
                "consent_recorded": bool(current["consent_recorded"]),
            },
            actor=actor, at=at, status="pending",
        )
        repo.update("transfer", transfer_id, {"effective_on": effective},
                    actor=actor, at=at)
        updated = repo.transition("transfer", transfer_id, "completed",
                                  actor=actor, at=at, domain=True)
        return {"transfer": updated, "registration": registration}


def offer_waitlist_place(
    repo: Repository, entry_id: int, *, offered_on: str, actor: str, at: str,
    offer_days: int = 7, division_capacity: int | None = None,
) -> Row:
    offered = parse_date(offered_on, field="offered_on")
    if offer_days <= 0:
        raise InputError("offer_days", "offer window must be positive")
    with repo.store.transaction():
        entry = repo.get("waitlist-entry", entry_id)
        if entry["status"] != "waiting":
            raise RefusalError("waitlist_not_waiting", f"entry is {entry['status']}")
        if division_capacity is not None:
            active = repo.store.scalar(
                "SELECT COUNT(*) FROM teams WHERE division_id = ? AND status = 'active'",
                (int(entry["division_id"]),),
            )
            if int(active or 0) >= division_capacity:
                raise RefusalError("division_full", "division has no free place")
        repo.update(
            "waitlist-entry", entry_id,
            {"offered_on": offered_on,
             "offer_expires_on": (offered + timedelta(days=offer_days)).isoformat()},
            actor=actor, at=at,
        )
        return repo.transition("waitlist-entry", entry_id, "offered",
                               actor=actor, at=at, domain=True)


def respond_waitlist_offer(
    repo: Repository, entry_id: int, *, accept: bool, on: str, actor: str, at: str,
    short_name: str = "",
) -> dict[str, object]:
    parse_date(on, field="on")
    expired = False
    with repo.store.transaction():
        entry = repo.get("waitlist-entry", entry_id)
        if entry["status"] != "offered":
            raise RefusalError("waitlist_not_offered", f"entry is {entry['status']}")
        if entry["offer_expires_on"] and on > str(entry["offer_expires_on"]):
            # Mark expired and commit that fact; raising inside the
            # transaction would roll the expiry back with the refusal.
            repo.transition("waitlist-entry", entry_id, "expired",
                            actor=actor, at=at, domain=True)
            expired = True
    if expired:
        raise RefusalError("offer_expired", "the waitlist offer has expired")
    with repo.store.transaction():
        entry = repo.get("waitlist-entry", entry_id)
        if not accept:
            updated = repo.transition("waitlist-entry", entry_id, "declined",
                                      actor=actor, at=at, domain=True)
            return {"entry": updated, "team": None}
        team = repo.create(
            "team",
            {
                "division_id": int(entry["division_id"]),
                "name": entry["team_name"],
                "short_name": short_name or str(entry["team_name"])[:3].upper(),
                "contact_name": entry["contact_name"],
                "contact_email": entry["contact_email"],
            },
            actor=actor, at=at, status="forming",
        )
        updated = repo.transition("waitlist-entry", entry_id, "accepted",
                                  actor=actor, at=at, domain=True)
        return {"entry": updated, "team": team}
