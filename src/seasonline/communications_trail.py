"""Communication audit trail: who did what, and audience drift.

Sending snapshots the recipient count; the audience keeps moving
afterwards.  The trail replays the audit log for one communication,
recounts its audience today, and flags drift between the snapshot
and the live audience plus scheduled sends that are overdue.
"""

from __future__ import annotations

from dataclasses import dataclass as _communications_dc
from typing import NamedTuple

from seasonline.domain_operations import audience_count
from seasonline.errors import require_positive
from seasonline.repository import Repository
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict


class TrailEntry(NamedTuple):
    """One audit-log row for the communication, in sequence."""

    audit_id: int
    at: str
    actor: str  # trail entry actor
    action: str
    detail: str


@_communications_dc(frozen=True, slots=True)
class CommunicationTrail(BlockerVerdict):
    """Audit sequence, actor chain, audience drift and overdue flag."""

    communication_id: int
    status: str  # communication trail status
    entries: tuple[TrailEntry, ...]
    actors: tuple[str, ...]
    stored_recipients: int
    live_recipients: int
    recipient_drift: int
    overdue: bool


def assess_communication_trail(
        communication_id: int, status: str, scheduled_on: str | None,
        stored_recipients: int, live_recipients: int,
        entries: tuple[TrailEntry, ...], *, as_of: str) -> CommunicationTrail:
    """Judge one communication's trail against an explicit as-of date."""
    require_positive(communication_id, "communication_id",
                     "communication id must be positive")
    assess_as_of_day = parse_date(as_of, field="as_of")
    assess_overdue = bool(status == "scheduled" and scheduled_on
                   and parse_date(scheduled_on, field="scheduled_on") < assess_as_of_day)
    assess_actors: list[str] = []
    for assess_entry in entries:
        if assess_entry.actor not in assess_actors:
            assess_actors.append(assess_entry.actor)
    assess_blockers: list[str] = []
    if assess_overdue:
        assess_blockers.append("scheduled_overdue")
    if status == "sent" and stored_recipients != live_recipients:
        assess_blockers.append("recipient_drift")
    if not entries:
        assess_blockers.append("no_audit_trail")
    return CommunicationTrail(
        communication_id=communication_id, status=status, entries=entries,
        actors=tuple(assess_actors), stored_recipients=stored_recipients,
        live_recipients=live_recipients,
        recipient_drift=live_recipients - stored_recipients,
        overdue=assess_overdue, blockers=tuple(assess_blockers))


def communication_trail(repo: Repository, communication_id: int, *,
                        as_of: str) -> dict[str, object]:
    """Trail view: audit rows in order, live recount, drift, overdue."""
    communication = repo.get("communication", communication_id)
    communication_audit_rows = repo.store.query(
        "SELECT id, at, actor, action, detail FROM audit_log"
        " WHERE entity = 'communication' AND entity_id = ? ORDER BY id",
        (communication_id,))
    verdict = assess_communication_trail(
        communication_id, str(communication["status"]),
        communication["scheduled_on"], int(communication["recipients"] or 0),
        audience_count(repo, communication),
        tuple(TrailEntry(int(row["id"]), str(row["at"]), str(row["actor"]),
                         str(row["action"]), str(row["detail"] or ""))
              for row in communication_audit_rows),
        as_of=as_of)
    return {
        "communication_id": communication_id,
        "subject": communication["subject"], "audience": communication["audience"],
        "status": verdict.status, "scheduled_on": communication["scheduled_on"],
        "sent_on": communication["sent_on"], "overdue": verdict.overdue,
        "stored_recipients": verdict.stored_recipients,
        "live_recipients": verdict.live_recipients,
        "recipient_drift": verdict.recipient_drift,
        "actors": list(verdict.actors), "blockers": list(verdict.blockers),
        "ok": verdict.ok,
        "entries": [communication_entry._asdict() for communication_entry in verdict.entries],
    }
