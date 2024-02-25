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
from seasonline.fees_writeoff import assess_write_off
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date


def _open_requests(repo: Repository, invoice_id: int) -> int:
    row = repo.store.query_one(
        "SELECT COUNT(*) AS open_count FROM write_off_requests"
        " WHERE invoice_id = ? AND status IN ('requested','approved')",
        (invoice_id,))
    return int(row["open_count"]) if row is not None else 0


@atomic("request_write_off")
def request_write_off(repo: Repository, invoice_id: int, *, amount_cents: int,
                      reason: str, requested_by: str, requested_on: str,
                      actor: str, at: str) -> Row:
    """Open a write-off request against an open invoice balance."""
    invoice = refresh_invoice(repo, invoice_id, at=at)
    verdict = assess_write_off(
        invoice_status=str(invoice["status"]),
        balance_cents=int(invoice["balance_cents"] or 0),
        amount_cents=amount_cents, reason=reason,
        requested_by=requested_by, requested_on=requested_on,
        open_requests=_open_requests(repo, invoice_id))
    verdict.require_ok("write_off_blocked")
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
    invoice = refresh_invoice(repo, invoice_id, at=at)
    verdict = assess_write_off(
        invoice_status=str(invoice["status"]),
        balance_cents=int(invoice["balance_cents"] or 0),
        amount_cents=int(request["amount_cents"]),
        reason=str(request["reason"]),
        requested_by=str(request["requested_by"]),
        requested_on=str(request["requested_on"]),
        decided_by=decided_by, decided_on=decided_on)
    verdict.require_ok("write_off_blocked")
    repo.update(
        "write-off-request", request_id,
        {"decided_by": decided_by.strip(), "decided_on": decided_on,
         "decision_notes": notes.strip() or None},
        actor=actor, at=at)
    if not approve:
        rejected = repo.domain_transition(
            "write-off-request", request_id, "rejected", actor, at,
            reason=notes.strip())
        return {"request": rejected, "invoice": invoice, "credit_note": None,
                "applied_cents": 0, "remaining_cents": verdict.balance_cents}
    repo.domain_transition("write-off-request", request_id, "approved",
                           actor, at, reason=notes.strip())
    note = issue_credit_note(
        repo, invoice_id, amount_cents=int(request["amount_cents"]),
        issued_on=decided_on, reason=f"Write-off: {request['reason']}",
        actor=actor, at=at)
    repo.update("write-off-request", request_id,
                {"credit_note_id": int(note["id"])}, actor=actor, at=at)
    applied = repo.domain_transition(
        "write-off-request", request_id, "applied", actor, at)
    settled = refresh_invoice(repo, invoice_id, at=at)
    if verdict.full:
        settled = repo.domain_transition(
            "invoice", invoice_id, "written-off", actor, at,
            reason=str(request["reason"]))
    return {"request": applied, "invoice": settled, "credit_note": note,
            "applied_cents": int(request["amount_cents"]),
            "remaining_cents": verdict.remaining_cents}
