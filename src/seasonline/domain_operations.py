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

from seasonline.domain_eligibility import eligibility_findings, registration_window_dates
from seasonline.eligibility_windows import TransferRequest, transfer_verdict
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
_AUDIENCE_QUERIES = {"all-teams": (
        "SELECT COUNT(*) FROM teams WHERE status = 'active'"
        " AND contact_email IS NOT NULL", None), "division": (
        "SELECT COUNT(*) FROM teams WHERE division_id = ?"
        " AND status = 'active' AND contact_email IS NOT NULL", "division_id"), "team": (
        "SELECT COUNT(*) FROM teams WHERE id = ?"
        " AND contact_email IS NOT NULL", "team_id"), "officials": (
        "SELECT COUNT(*) FROM officials WHERE status = 'active'"
        " AND email IS NOT NULL", None), "players": (
        "SELECT COUNT(DISTINCT p.id) FROM players p"
        " JOIN registrations r ON r.player_id = p.id AND r.status = 'approved'"
        " WHERE p.email IS NOT NULL", None),}


def audience_count(repo: Repository, communication: Row) -> int:
    audience_sql, audience_param_field = _AUDIENCE_QUERIES[str(communication["audience"])]
    audience_params = () if audience_param_field is None else (communication[audience_param_field],)
    return repo.store.scalar_int(audience_sql, audience_params)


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
    send_recipients = audience_count(repo, comm)
    if send_recipients == 0:
        raise RefusalError("audience_empty", "audience resolves to zero recipients")
    repo.update("communication", communication_id, {"sent_on": sent_on}, actor=actor, at=at)
    repo.set_derived("communication", communication_id, {"recipients": send_recipients}, at=at)
    return repo.domain_transition("communication", communication_id, "sent", actor, at)


@atomic("request_transfer")
def request_transfer(repo: Repository, *, player_id: int, to_team_id: int, requested_on: str,
    actor: str, at: str, fee_cents: int = 0, reason: str = "",) -> Row:
    parse_date(requested_on, field="requested_on")
    request_current_registration = repo.store.query_one(
        "SELECT * FROM registrations WHERE player_id = ? AND status = 'approved'"
        " ORDER BY id DESC LIMIT 1", (player_id,),
    )
    if request_current_registration is None:
        raise RefusalError("transfer_no_registration",
                           "player has no approved registration to transfer from")
    if int(request_current_registration["team_id"]) == to_team_id:
        raise RefusalError("transfer_same_team", "player already plays for that team")
    request_open_transfer = repo.store.query_one("SELECT id FROM transfers WHERE player_id = ?"
        " AND status IN ('requested','approved')", (player_id,),
    )
    if request_open_transfer is not None:
        raise RefusalError("transfer_open", "a transfer is already open for this player")
    return repo.create("transfer",
        {"player_id": player_id, "from_team_id": int(request_current_registration["team_id"]),
            "to_team_id": to_team_id, "season_id": int(request_current_registration["season_id"]),
            "requested_on": requested_on, "fee_cents": fee_cents, "reason": reason or None,},
        actor=actor, at=at, status="requested",)


@atomic("decide_transfer")
def decide_transfer(repo: Repository, transfer_id: int, *, approve: bool, actor: str, at: str,
    effective_on: str | None = None, reason: str = "",
    clearance_certificate: bool = False,) -> dict[str, object]:
    transfer = repo.get("transfer", transfer_id)
    require_status(transfer, ("requested", "approved"), "transfer_not_open", "transfer")
    if not approve:
        require_reason(reason)
        decide_updated = repo.domain_transition(
            "transfer", transfer_id, "rejected", actor, at, reason=reason)
        return {"transfer": decide_updated, "registration": None}
    effective = effective_on or str(transfer["requested_on"])
    parse_date(effective, field="effective_on")
    decide_transfer_registration = repo.store.query_one(
        "SELECT * FROM registrations WHERE player_id = ? AND team_id = ?"
        " AND season_id = ? AND status = 'approved'",
        (int(transfer["player_id"]), int(transfer["from_team_id"]), int(transfer["season_id"])),
    )
    if decide_transfer_registration is None:
        raise RefusalError("transfer_source_gone", "source registration is no longer approved")
    # The write path judges the same window, one-per-season limit and
    # clearance certificate as the transfer-check view; a backdated
    # effective date cannot smuggle a late request into the window.
    if effective < str(transfer["requested_on"]):
        raise RefusalError("transfer_effective_before_request",
            f"effective {effective} before requested {transfer['requested_on']}")
    destination, _division, destination_season = repo.team_context(
        int(transfer["to_team_id"]))
    if int(destination_season["id"]) != int(transfer["season_id"]):
        raise RefusalError("transfer_season_mismatch",
            "destination team plays in a different season")
    completed = repo.store.scalar_int(
        "SELECT COUNT(*) FROM transfers WHERE player_id = ?"
        " AND season_id = ? AND status = 'completed'",
        (int(transfer["player_id"]), int(transfer["season_id"])))
    from_team = repo.get("team", int(transfer["from_team_id"]))
    verdict = transfer_verdict(
        TransferRequest(from_team=str(from_team["name"]),
                        to_team=str(destination["name"]),
                        cup_appearances_for_other=0,
                        transfers_this_season=completed,
                        has_clearance_certificate=clearance_certificate),
        *registration_window_dates(destination_season),
        parse_date(effective, field="effective_on"))
    if not verdict.eligible:
        raise RefusalError("transfer_ineligible", "; ".join(verdict.reasons))
    findings = eligibility_findings(
        repo, player_id=int(transfer["player_id"]),
        team_id=int(transfer["to_team_id"]),
        on=parse_date(effective, field="effective_on"), for_transfer=True)
    if findings:
        raise RefusalError("transfer_ineligible",
            "; ".join(str(item["message"]) for item in findings))
    repo.domain_transition("registration", int(decide_transfer_registration["id"]), "transferred",
        actor, at, reason=f"transfer {transfer_id}")
    decide_registration = repo.create("registration",
        {"player_id": int(transfer["player_id"]), "team_id": int(transfer["to_team_id"]),
            "season_id": int(transfer["season_id"]),
            "registered_on": effective, "eligible_from": effective,
            "consent_recorded": bool(decide_transfer_registration["consent_recorded"]),},
        actor=actor, at=at, status="pending",)
    repo.update("transfer", transfer_id, {"effective_on": effective}, actor=actor, at=at)
    decide_updated = repo.domain_transition("transfer", transfer_id, "completed", actor, at)
    return {"transfer": decide_updated, "registration": decide_registration}


@atomic("offer_waitlist_place")
def offer_waitlist_place(repo: Repository, entry_id: int, *, offered_on: str, actor: str, at: str,
    offer_days: int = 7, division_capacity: int | None = None,) -> Row:
    offer_offered = parse_date(offered_on, field="offered_on")
    require_positive(offer_days, "offer_days", "offer window must be positive")
    offer_offered_place = repo.get("waitlist-entry", entry_id)
    require_status(offer_offered_place, ("waiting",), "waitlist_not_waiting", "entry")
    offer_ahead = repo.store.query_one("SELECT id, team_name FROM waitlist_entries"
        " WHERE division_id = ? AND status = 'waiting'"
        " AND (joined_on < ? OR (joined_on = ? AND id < ?))"
        " ORDER BY joined_on, id LIMIT 1",
        (int(offer_offered_place["division_id"]), offer_offered_place["joined_on"],
         offer_offered_place["joined_on"], entry_id))
    if offer_ahead is not None:
        raise RefusalError("waitlist_out_of_order",
            f"{offer_ahead['team_name']} joined earlier and is ahead in the queue")
    if division_capacity is not None:
        offer_active = repo.store.scalar_int(
            "SELECT COUNT(*) FROM teams WHERE division_id = ? AND status = 'active'",
            (int(offer_offered_place["division_id"]),),)
        if offer_active >= division_capacity:
            raise RefusalError("division_full", "division has no free place")
    repo.update("waitlist-entry", entry_id, {"offered_on": offered_on,
         "offer_expires_on": (offer_offered + timedelta(days=offer_days)).isoformat()},
        actor=actor, at=at,)
    return repo.domain_transition("waitlist-entry", entry_id, "offered", actor, at)


def respond_waitlist_offer(
    repo: Repository, entry_id: int, *, accept: bool, on: str, actor: str, at: str,
    short_name: str = "",) -> dict[str, object]:
    """Accept or decline a waitlist offer in one transaction.

    An expired offer is marked expired inside the transaction and
    the refusal is raised only after that write commits -- raising
    inside would roll the expiry back with the refusal.
    """
    respond_responded_day = parse_date(on, field="on").isoformat()
    respond_expired = False
    respond_result: dict[str, object] = {}
    with repo.store.transaction():
        respond_responded_entry = repo.get("waitlist-entry", entry_id)
        require_status(respond_responded_entry, ("offered",), "waitlist_not_offered", "entry")
        respond_offer_expiry = respond_responded_entry["offer_expires_on"]
        if respond_offer_expiry and respond_responded_day > str(respond_offer_expiry):
            repo.domain_transition("waitlist-entry", entry_id, "expired", actor, at)
            respond_expired = True
        elif not accept:
            updated = repo.domain_transition("waitlist-entry", entry_id, "declined", actor, at)
            respond_result = {"entry": updated, "team": None}
        elif accept:
            respond_team = repo.create("team",
                {"division_id": int(respond_responded_entry["division_id"]),
                 "name": respond_responded_entry["team_name"], "short_name": short_name
                 or str(respond_responded_entry["team_name"])[:3].upper(),
                 "contact_name": respond_responded_entry["contact_name"],
                 "contact_email": respond_responded_entry["contact_email"]},
                actor=actor, at=at, status="forming")
            updated = repo.domain_transition("waitlist-entry", entry_id, "accepted", actor, at)
            respond_result = {"entry": updated, "team": respond_team}
    if respond_expired:
        raise RefusalError("offer_expired", "the waitlist offer has expired")
    return respond_result
