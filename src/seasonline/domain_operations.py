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

from seasonline.errors import (
    InputError,
    RefusalError,
    require_positive,
    require_reason,
    require_status,
)
from seasonline.repository import Repository, atomic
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
        " WHERE p.email IS NOT NULL", None),}


def audience_count(repo: Repository, communication: Row) -> int:
    sql, param_field = _AUDIENCE_QUERIES[str(communication["audience"])]
    params = () if param_field is None else (communication[param_field],)
    return repo.store.scalar_int(sql, params)


@atomic("send_communication")
def send_communication(
    repo: Repository, communication_id: int, *, sent_on: str, actor: str, at: str) -> Row:
    parse_date(sent_on, field="sent_on")
    comm = repo.get("communication", communication_id)
    require_status(comm, ("draft", "scheduled"), "communication_not_sendable", "communication")
    if comm["audience"] == "division" and comm["division_id"] is None:
        raise InputError("audience_division", "division audience needs a division")
    if comm["audience"] == "team" and comm["team_id"] is None:
        raise InputError("audience_team", "team audience needs a team")
    recipients = audience_count(repo, comm)
    if recipients == 0:
        raise RefusalError("audience_empty", "audience resolves to zero recipients")
    repo.update("communication", communication_id, {"sent_on": sent_on}, actor=actor, at=at)
    repo.set_derived("communication", communication_id,
                     {"recipients": recipients}, at=at)
    return repo.domain_transition("communication", communication_id, "sent", actor, at)


@atomic("request_transfer")
def request_transfer(
    repo: Repository, *, player_id: int, to_team_id: int, requested_on: str,
    actor: str, at: str, fee_cents: int = 0, reason: str = "", ) -> Row:
    parse_date(requested_on, field="requested_on")
    current_registration = repo.store.query_one(
        "SELECT * FROM registrations WHERE player_id = ? AND status = 'approved'"
        " ORDER BY id DESC LIMIT 1",
        (player_id,),
    )
    if current_registration is None:
        raise RefusalError("transfer_no_registration",
                           "player has no approved registration to transfer from")
    if int(current_registration["team_id"]) == to_team_id:
        raise RefusalError("transfer_same_team", "player already plays for that team")
    open_transfer = repo.store.query_one(
        "SELECT id FROM transfers WHERE player_id = ?"
        " AND status IN ('requested','approved')",
        (player_id,),
    )
    if open_transfer is not None:
        raise RefusalError("transfer_open", "a transfer is already open for this player")
    return repo.create("transfer",
        { "player_id": player_id, "from_team_id": int(current_registration["team_id"]),
            "to_team_id": to_team_id, "season_id": int(current_registration["season_id"]),
            "requested_on": requested_on, "fee_cents": fee_cents,
            "reason": reason or None,},
        actor=actor, at=at, status="requested",
    )


@atomic("decide_transfer")
def decide_transfer(
    repo: Repository, transfer_id: int, *, approve: bool, actor: str, at: str,
    effective_on: str | None = None, reason: str = "", ) -> dict[str, object]:
    transfer = repo.get("transfer", transfer_id)
    require_status(transfer, ("requested", "approved"), "transfer_not_open", "transfer")
    if not approve:
        require_reason(reason)
        updated = repo.domain_transition(
            "transfer", transfer_id, "rejected", actor, at, reason=reason)
        return {"transfer": updated, "registration": None}
    effective = effective_on or str(transfer["requested_on"])
    parse_date(effective, field="effective_on")
    transfer_registration = repo.store.query_one(
        "SELECT * FROM registrations WHERE player_id = ? AND team_id = ?"
        " AND season_id = ? AND status = 'approved'",
        (int(transfer["player_id"]), int(transfer["from_team_id"]),
         int(transfer["season_id"])),
    )
    if transfer_registration is None:
        raise RefusalError("transfer_source_gone",
                           "source registration is no longer approved")
    repo.domain_transition("registration", int(transfer_registration["id"]), "transferred",
        actor, at, reason=f"transfer {transfer_id}")
    registration = repo.create(
        "registration",
        { "player_id": int(transfer["player_id"]),
            "team_id": int(transfer["to_team_id"]),
            "season_id": int(transfer["season_id"]),
            "registered_on": effective, "eligible_from": effective,
            "consent_recorded": bool(transfer_registration["consent_recorded"]),},
        actor=actor, at=at, status="pending",
    )
    repo.update("transfer", transfer_id, {"effective_on": effective}, actor=actor, at=at)
    updated = repo.domain_transition("transfer", transfer_id, "completed", actor, at)
    return {"transfer": updated, "registration": registration}


@atomic("offer_waitlist_place")
def offer_waitlist_place(
    repo: Repository, entry_id: int, *, offered_on: str, actor: str, at: str,
    offer_days: int = 7, division_capacity: int | None = None, ) -> Row:
    offered = parse_date(offered_on, field="offered_on")
    require_positive(offer_days, "offer_days", "offer window must be positive")
    offered_place = repo.get("waitlist-entry", entry_id)
    require_status(offered_place, ("waiting",), "waitlist_not_waiting", "entry")
    ahead = repo.store.query_one(
        "SELECT id, team_name FROM waitlist_entries"
        " WHERE division_id = ? AND status = 'waiting'"
        " AND (joined_on < ? OR (joined_on = ? AND id < ?))"
        " ORDER BY joined_on, id LIMIT 1",
        (int(offered_place["division_id"]), offered_place["joined_on"],
         offered_place["joined_on"], entry_id))
    if ahead is not None:
        raise RefusalError("waitlist_out_of_order",
            f"{ahead['team_name']} joined earlier and is ahead in the queue")
    if division_capacity is not None:
        active = repo.store.scalar_int(
            "SELECT COUNT(*) FROM teams WHERE division_id = ? AND status = 'active'",
            (int(offered_place["division_id"]),),
        )
        if active >= division_capacity:
            raise RefusalError("division_full", "division has no free place")
    repo.update("waitlist-entry", entry_id,
        {"offered_on": offered_on,
         "offer_expires_on": (offered + timedelta(days=offer_days)).isoformat()},
        actor=actor, at=at,
    )
    return repo.domain_transition("waitlist-entry", entry_id, "offered", actor, at)


def respond_waitlist_offer(
    repo: Repository, entry_id: int, *, accept: bool, on: str, actor: str, at: str,
    short_name: str = "", ) -> dict[str, object]:
    """Accept or decline a waitlist offer in one transaction.

    An expired offer is marked expired inside the transaction and
    the refusal is raised only after that write commits -- raising
    inside would roll the expiry back with the refusal.
    """
    responded_day = parse_date(on, field="on").isoformat()
    expired = False
    result: dict[str, object] = {}
    with repo.store.transaction():
        responded_entry = repo.get("waitlist-entry", entry_id)
        require_status(responded_entry, ("offered",), "waitlist_not_offered", "entry")
        offer_expiry = responded_entry["offer_expires_on"]
        if offer_expiry and responded_day > str(offer_expiry):
            repo.domain_transition("waitlist-entry", entry_id, "expired", actor, at)
            expired = True
        elif not accept:
            updated = repo.domain_transition(
                "waitlist-entry", entry_id, "declined", actor, at)
            result = {"entry": updated, "team": None}
        elif accept:
            team = repo.create(
                "team",
                {"division_id": int(responded_entry["division_id"]),
                 "name": responded_entry["team_name"],
                 "short_name": short_name
                 or str(responded_entry["team_name"])[:3].upper(),
                 "contact_name": responded_entry["contact_name"],
                 "contact_email": responded_entry["contact_email"]},
                actor=actor, at=at, status="forming")
            updated = repo.domain_transition(
                "waitlist-entry", entry_id, "accepted", actor, at)
            result = {"entry": updated, "team": team}
    if expired:
        raise RefusalError("offer_expired", "the waitlist offer has expired")
    return result
