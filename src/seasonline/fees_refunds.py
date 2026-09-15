"""Withdrawal refunds: unused season fraction, deadline enforced.

Cash already paid is refunded for the unused fraction (less any admin
fee, refused if it would exceed the gross refund); the unused
fraction of the still-open balance is credited, so the invoice left
behind is exactly the elapsed share.  The cash leg is recorded as a
``refunded`` payment row with zero unallocated cents, keeping it out
of unallocated-payment totals while leaving an auditable record.
"""

from __future__ import annotations

from seasonline.domain_fees import refresh_invoice, sync_invoice_status
from seasonline.domain_payments import issue_credit_note
from seasonline.errors import RefusalError
from seasonline.fees_allocation import refund_proration
from seasonline.money import allocate_cents
from seasonline.refund_party import unwind_invoice_allocations
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date

REFUNDABLE = ("issued", "part-paid", "overdue", "paid")


@atomic("refund_withdrawal")
def refund_withdrawal(
    repo: Repository, invoice_id: int, *, withdrawn_on: str,
    refund_deadline_on: str, actor: str, at: str,
    admin_fee_cents: int = 0) -> dict[str, object]:
    """Refund the unused fraction of an invoice on withdrawal."""
    withdrawn = parse_date(withdrawn_on, field="withdrawn_on")
    deadline = parse_date(refund_deadline_on, field="refund_deadline_on")
    if withdrawn > deadline:
        raise RefusalError("refund_deadline",
            f"withdrawn {withdrawn_on} after refund deadline"
            f" {refund_deadline_on}")
    refund_invoice = refresh_invoice(repo, invoice_id, at=at)
    if refund_invoice["status"] not in REFUNDABLE:
        raise RefusalError("refund_invoice_status",
            f"invoice is {refund_invoice['status']}; nothing to refund")
    prior = repo.store.scalar_int(
        "SELECT (SELECT COUNT(*) FROM payments WHERE invoice_id = ?"
        " AND status = 'refunded' AND reference LIKE 'Withdrawal refund%')"
        " + (SELECT COUNT(*) FROM credit_notes WHERE invoice_id = ?"
        " AND reason LIKE 'Withdrawal refund%')", (invoice_id, invoice_id))
    if prior:
        raise RefusalError("refund_already",
            f"invoice {invoice_id} already had a withdrawal refund")
    season = repo.get("season", int(refund_invoice["season_id"]))
    paid_cents = int(refund_invoice["paid_cents"] or 0)
    balance_cents = int(refund_invoice["balance_cents"] or 0)
    refund = refund_proration(
        paid_cents, parse_date(str(season["starts_on"])),
        parse_date(str(season["ends_on"])), withdrawn,
        admin_fee_cents=admin_fee_cents)
    credit_cents = allocate_cents(
        balance_cents, [refund.elapsed_days, refund.unused_days])[1] \
        if balance_cents > 0 else 0
    # The credited leg: credit granted for the whole season is
    # withdrawn for the unused fraction, newest notes first, so the
    # invoice left behind is exactly the elapsed share across all
    # three legs (cash, credit, open balance).
    credited_cents = int(refund_invoice["credited_cents"] or 0)
    credited_reversed = allocate_cents(
        credited_cents, [refund.elapsed_days, refund.unused_days])[1] \
        if credited_cents > 0 else 0
    remaining_reversal = credited_reversed
    for note in repo.list_rows("credit-note", status="applied",
                               filters={"invoice_id": invoice_id}):
        if remaining_reversal <= 0:
            break
        applied = int(note["applied_cents"] or 0)
        take = min(applied, remaining_reversal)
        if take:
            repo.set_derived("credit-note", int(note["id"]),
                             {"applied_cents": applied - take}, at=at)
            remaining_reversal -= take
    # The cash leg leaves held money: unwind the allocations that
    # held it newest-first, then credit the same amount back so the
    # invoice balance stays exactly the elapsed share.  Unwinding
    # first also lifts the balance the credit-note cap judges.
    if refund.refund_cents > 0:
        unwound = unwind_invoice_allocations(
            repo, invoice_id, refund.refund_cents, actor=actor, at=at,
            reason=f"Withdrawal refund {withdrawn_on}")
        if unwound != refund.refund_cents:
            raise RefusalError("refund_unwind_short",
                f"allocations cover {unwound} of {refund.refund_cents}")
    credit_note: Row | None = None
    if credit_cents + refund.refund_cents > 0:
        credit_note = issue_credit_note(
            repo, invoice_id, amount_cents=credit_cents + refund.refund_cents,
            issued_on=withdrawn_on, actor=actor, at=at,
            reason=f"Withdrawal refund {withdrawn_on}")
    refund_payment: Row | None = None
    if refund.refund_cents > 0:
        refund_payment = repo.create("payment",
            {"invoice_id": invoice_id, "team_id": refund_invoice["team_id"],
             "player_id": refund_invoice["player_id"],
             "received_on": withdrawn_on,
             "amount_cents": refund.refund_cents,
             "method": "bank-transfer",
             "reference": f"Withdrawal refund invoice {invoice_id}"},
            actor=actor, at=at, status="refunded")
        repo.set_derived(
            "payment", int(refund_payment["id"]),
            {"allocated_cents": 0, "unallocated_cents": 0}, at=at)
        refund_payment = repo.get("payment", int(refund_payment["id"]))
    settled = sync_invoice_status(
        repo, invoice_id, actor=actor, at=at, as_of=withdrawn_on)
    return {"invoice": settled, "refund_cents": refund.refund_cents,
            "gross_refund_cents": refund.gross_refund_cents,
            "admin_fee_cents": admin_fee_cents,
            "credit_cents": credit_cents, "credit_note": credit_note,
            "credited_reversed_cents": credited_reversed,
            "refund_payment": refund_payment,
            "elapsed_days": refund.elapsed_days,
            "unused_days": refund.unused_days,
            "season_days": refund.season_days}
