"""Write-off approval workflow: request, decide, apply atomically.

Requesting judges the invoice through the pure verdict and stores a
``requested`` row; deciding re-judges against the live balance (a
payment landing between request and decision can make the amount
excessive, and that must refuse rather than clamp), enforces
separation of duties, and on approval applies the forgiveness as a
credit note so the ledger identity keeps reconciling.  A full
write-off then marks the invoice ``written-off`` instead of ``paid``:
the money was forgiven, not received.
"""

from __future__ import annotations

from seasonline.domain_fees import refresh_invoice
from seasonline.domain_payments import issue_credit_note
from seasonline.errors import refuse_status
from seasonline.fees_writeoff import WriteOffVerdict, assess_write_off
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    INVOICE_PLAYER_LEFT_JOIN,
    INVOICE_TEAM_LEFT_JOIN,
)
from seasonline.store import Row
from seasonline.timeutil import as_of_date, parse_date


def _open_requests(repo: Repository, invoice_id: int) -> int:
    open_row = repo.store.query_one(
        "SELECT COUNT(*) AS open_count FROM write_off_requests"
        " WHERE invoice_id = ? AND status IN ('requested','approved')",
        (invoice_id,))
    return int(open_row["open_count"]) if open_row is not None else 0


def _judge_write_off(repo: Repository, invoice: Row, *, amount_cents: int,
                     reason: str, requested_by: str, requested_on: str,
                     decided_by: str = "", decided_on: str = "") -> WriteOffVerdict:
    """Pure verdict over the live invoice, refusing with every blocker.

    Request and decision judge the same facts; the decision adds its
    officer and date so separation of duties is checked in the same
    verdict rather than beside it.
    """
    judge_verdict = assess_write_off(
        invoice_status=str(invoice["status"]),
        balance_cents=int(invoice["balance_cents"] or 0),
        amount_cents=amount_cents, reason=reason,
        requested_by=requested_by, requested_on=requested_on,
        decided_by=decided_by or None, decided_on=decided_on or None,
        open_requests=_open_requests(repo, int(invoice["id"]))
        if not decided_by else 0)
    judge_verdict.require_ok("write_off_blocked")
    return judge_verdict


@atomic("request_write_off")
def request_write_off(repo: Repository, invoice_id: int, *, amount_cents: int,
                      reason: str, requested_by: str, requested_on: str,
                      actor: str, at: str) -> Row:
    """Open a write-off request against an open requested_invoice balance."""
    requested_invoice = refresh_invoice(repo, invoice_id, at=at)
    _judge_write_off(repo, requested_invoice, amount_cents=amount_cents,
                     reason=reason, requested_by=requested_by,
                     requested_on=requested_on)
    return repo.create(
        "write-off-request",
        {"invoice_id": invoice_id, "amount_cents": amount_cents,
         "reason": reason.strip(), "requested_by": requested_by.strip(),
         "requested_on": requested_on},
        actor=actor, at=at, status="requested")


@atomic("decide_write_off")
def decide_write_off(repo: Repository, request_id: int, *, approve: bool,
                     decided_by: str, decided_on: str, actor: str, at: str,
                     notes: str = "") -> dict[str, object]:
    """Approve (and apply) or reject one open write-off request."""
    parse_date(decided_on, field="decided_on")
    request = repo.get("write-off-request", request_id)
    refuse_status(request, ("approved", "rejected", "applied"),
                  "write_off_not_requested", "write-off request")
    invoice_id = int(request["invoice_id"])
    decided_invoice = refresh_invoice(repo, invoice_id, at=at)
    decide_verdict = _judge_write_off(
        repo, decided_invoice, amount_cents=int(request["amount_cents"]),
        reason=str(request["reason"]),
        requested_by=str(request["requested_by"]),
        requested_on=str(request["requested_on"]),
        decided_by=decided_by, decided_on=decided_on)
    repo.update("write-off-request", request_id,
        {"decided_by": decided_by.strip(), "decided_on": decided_on,
         "decision_notes": notes.strip() or None}, actor=actor, at=at)
    if not approve:
        rejected = repo.domain_transition(
            "write-off-request", request_id, "rejected", actor, at,
            reason=notes.strip())
        return {"request": rejected, "invoice": decided_invoice, "credit_note": None,
                "applied_cents": 0, "remaining_cents": decide_verdict.balance_cents}
    repo.domain_transition("write-off-request", request_id, "approved",
                           actor, at, reason=notes.strip())
    note = issue_credit_note(
        repo, invoice_id, amount_cents=int(request["amount_cents"]),
        issued_on=decided_on, reason=f"Write-off: {request['reason']}", actor=actor, at=at)
    repo.update("write-off-request", request_id,
                {"credit_note_id": int(note["id"])}, actor=actor, at=at)
    applied = repo.domain_transition(
        "write-off-request", request_id, "applied", actor, at)
    settled = refresh_invoice(repo, invoice_id, at=at)
    if decide_verdict.full:
        settled = repo.domain_transition(
            "invoice", invoice_id, "written-off", actor, at,
            reason=str(request["reason"]))
    return {"request": applied, "invoice": settled, "credit_note": note,
            "applied_cents": int(request["amount_cents"]),
            "remaining_cents": decide_verdict.remaining_cents}


def write_off_queue(repo: Repository, *, as_of: str,
                    season_id: int | None = None) -> dict[str, object]:
    """Pending write-off requests oldest first, with queue totals.

    The queue is the decider's work list: each request names its
    invoice, party, amount, requester and age at ``as_of``, and the
    totals separate requested from approved-but-unapplied money so a
    stalled approval is visible instead of hiding inside one sum.
    """
    queue_day = as_of_date(as_of)
    season_filter = " AND i.season_id = ?" if season_id is not None else ""
    params: tuple[object, ...] = ((queue_day.isoformat(), season_id)
                                  if season_id is not None
                                  else (queue_day.isoformat(),))
    queue_rows = repo.store.query(
        "SELECT w.id AS request_id, w.invoice_id, w.amount_cents,"
        " w.reason, w.requested_by, w.requested_on, w.status,"
        " i.season_id, i.balance_cents, i.due_on,"
        " CAST(julianday(?) - julianday(w.requested_on) AS INTEGER)"
        " AS age_days, t.name AS team, p.full_name AS player"
        " FROM write_off_requests w"
        " JOIN invoices i ON i.id = w.invoice_id"
        + INVOICE_TEAM_LEFT_JOIN
        + INVOICE_PLAYER_LEFT_JOIN +
        " WHERE w.status IN ('requested','approved')"
        + season_filter +
        " ORDER BY w.requested_on, w.id", params)
    def queue_slice(status: str) -> tuple[int, int]:
        """(count, cents) of queue queue_rows in one status."""
        chosen = [write_row for write_row in queue_rows if write_row["status"] == status]
        return len(chosen), sum(int(write_row["amount_cents"]) for write_row in chosen)

    requested_count, requested_cents = queue_slice("requested")
    approved_count, approved_cents = queue_slice("approved")
    return {
        "as_of": queue_day.isoformat(), "season_id": season_id,
        "requests": queue_rows,
        "pending_count": len(queue_rows),
        "pending_cents": sum(int(write_row["amount_cents"]) for write_row in queue_rows),
        "requested_count": requested_count,
        "requested_cents": requested_cents,
        "approved_count": approved_count,
        "approved_cents": approved_cents,
        "oldest_requested_on": queue_rows[0]["requested_on"] if queue_rows else None,
        "max_age_days": max((int(write_row["age_days"]) for write_row in queue_rows),
                            default=0)}
