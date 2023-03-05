"""Payments, allocation, reversal and credit notes.

Money movement against invoices: recording, FIFO allocation, reversal and
credit application.  Invoice totals/status are maintained by domain_fees;
this module owns the payment side of the ledger and refuses over-allocation
rather than clamping it.
"""

from __future__ import annotations

from seasonline.domain_fees import add_invoice_line, refresh_invoice, sync_invoice_status
from seasonline.money import percent_cents
from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date


def record_payment(
    repo: Repository, *, received_on: str, amount_cents: int, actor: str, at: str,
    team_id: int | None = None, player_id: int | None = None,
    invoice_id: int | None = None, method: str = "bank-transfer",
    reference: str = "",
) -> dict[str, object]:
    """Record a payment and allocate FIFO (or to the named invoice)."""
    parse_date(received_on, field="received_on")
    if amount_cents <= 0:
        raise InputError("payment_amount", "payment amount must be positive")
    if team_id is None and player_id is None and invoice_id is None:
        raise InputError("payment_party", "a payment needs a team, player or invoice")
    with repo.store.transaction():
        if invoice_id is not None:
            invoice = repo.get("invoice", invoice_id)
            team_id = team_id if team_id is not None else invoice["team_id"]
            player_id = player_id if player_id is not None else invoice["player_id"]
        payment = repo.create(
            "payment",
            {
                "invoice_id": invoice_id, "team_id": team_id, "player_id": player_id,
                "received_on": received_on, "amount_cents": amount_cents,
                "method": method, "reference": reference or None,
            },
            actor=actor, at=at, status="received",
        )
        allocations = allocate_payment(
            repo, int(payment["id"]), actor=actor, at=at, as_of=received_on,
            invoice_id=invoice_id,
        )
        return {"payment": repo.get("payment", int(payment["id"])),
                "allocations": allocations}


def allocate_payment(
    repo: Repository, payment_id: int, *, actor: str, at: str, as_of: str,
    invoice_id: int | None = None,
) -> list[Row]:
    parse_date(as_of, field="as_of")
    with repo.store.transaction():
        payment = repo.get("payment", payment_id)
        if payment["status"] in ("reversed", "refunded"):
            raise RefusalError("payment_closed", f"payment is {payment['status']}")
        allocated = int(repo.store.scalar(
            "SELECT COALESCE(SUM(amount_cents),0) FROM allocations"
            " WHERE payment_id = ? AND status = 'active'", (payment_id,)) or 0)
        remaining = int(payment["amount_cents"]) - allocated
        if remaining <= 0:
            raise RefusalError("payment_fully_allocated", "payment has nothing left")
        if invoice_id is not None:
            targets = [repo.get("invoice", invoice_id)]
        else:
            clauses = ["status IN ('issued','part-paid','overdue')", "balance_cents > 0"]
            params: list[object] = []
            if payment["team_id"] is not None:
                clauses.append("team_id = ?")
                params.append(payment["team_id"])
            if payment["player_id"] is not None:
                clauses.append("player_id = ?")
                params.append(payment["player_id"])
            targets = repo.store.query(
                "SELECT * FROM invoices WHERE " + " AND ".join(clauses)
                + " ORDER BY due_on, id",
                params,
            )
        created: list[Row] = []
        for invoice in targets:
            if remaining <= 0:
                break
            if invoice["status"] in ("void", "written-off", "draft", "paid"):
                raise RefusalError("invoice_not_allocatable",
                                   f"invoice {invoice['id']} is {invoice['status']}")
            balance = int(invoice["balance_cents"] or 0)
            if balance <= 0:
                continue
            amount = min(remaining, balance)
            created.append(repo.create(
                "allocation",
                {"payment_id": payment_id, "invoice_id": int(invoice["id"]),
                 "amount_cents": amount, "allocated_on": as_of},
                actor=actor, at=at, status="active",
            ))
            remaining -= amount
            sync_invoice_status(repo, int(invoice["id"]),
                                 actor=actor, at=at, as_of=as_of)
        total_allocated = int(payment["amount_cents"]) - remaining
        repo.set_derived("payment", payment_id,
                         {"allocated_cents": total_allocated,
                          "unallocated_cents": remaining}, at=at)
        target_status = "allocated" if remaining == 0 else "part-allocated"
        if created and payment["status"] != target_status:
            repo.transition("payment", payment_id, target_status,
                            actor=actor, at=at, domain=True)
        return created


def reverse_payment(
    repo: Repository, payment_id: int, *, actor: str, at: str, reason: str,
    as_of: str,
) -> Row:
    require_reason(reason)
    parse_date(as_of, field="as_of")
    with repo.store.transaction():
        payment = repo.get("payment", payment_id)
        if payment["status"] in ("reversed", "refunded"):
            raise RefusalError("payment_closed", f"payment is {payment['status']}")
        for allocation in repo.list_rows(
            "allocation", status="active", filters={"payment_id": payment_id}
        ):
            repo.transition("allocation", int(allocation["id"]), "reversed",
                            actor=actor, at=at, reason=reason, domain=True)
            sync_invoice_status(repo, int(allocation["invoice_id"]),
                                 actor=actor, at=at, as_of=as_of)
        repo.set_derived("payment", payment_id,
                         {"allocated_cents": 0,
                          "unallocated_cents": int(payment["amount_cents"])}, at=at)
        return repo.transition("payment", payment_id, "reversed",
                               actor=actor, at=at, reason=reason, domain=True)


def issue_credit_note(
    repo: Repository, invoice_id: int, *, amount_cents: int, issued_on: str,
    reason: str, actor: str, at: str,
) -> Row:
    require_reason(reason)
    parse_date(issued_on, field="issued_on")
    if amount_cents <= 0:
        raise InputError("credit_amount", "credit amount must be positive")
    with repo.store.transaction():
        invoice = refresh_invoice(repo, invoice_id, at=at)
        if invoice["status"] in ("void", "written-off", "draft"):
            raise RefusalError("invoice_not_creditable", f"invoice is {invoice['status']}")
        if amount_cents > int(invoice["balance_cents"] or 0):
            raise RefusalError("credit_exceeds_balance",
                               "credit exceeds the invoice balance")
        note = repo.create(
            "credit-note",
            {"invoice_id": invoice_id, "issued_on": issued_on,
             "amount_cents": amount_cents, "reason": reason},
            actor=actor, at=at, status="issued",
        )
        repo.set_derived("credit-note", int(note["id"]),
                         {"applied_cents": amount_cents}, at=at)
        repo.transition("credit-note", int(note["id"]), "applied",
                        actor=actor, at=at, domain=True)
        sync_invoice_status(repo, invoice_id, actor=actor, at=at, as_of=issued_on)
        return repo.get("credit-note", int(note["id"]))


def void_invoice(
    repo: Repository, invoice_id: int, *, actor: str, at: str, reason: str
) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        invoice = refresh_invoice(repo, invoice_id, at=at)
        if invoice["status"] in ("void", "written-off"):
            raise RefusalError("invoice_closed", f"invoice is {invoice['status']}")
        if int(invoice["paid_cents"] or 0) > 0:
            raise RefusalError("invoice_has_payments",
                               "reverse payments before voiding this invoice")
        return repo.transition("invoice", invoice_id, "void",
                               actor=actor, at=at, reason=reason, domain=True)


def apply_late_fees(
    repo: Repository, *, as_of: str, actor: str, at: str
) -> list[Row]:
    """Add a late-fee line to overdue invoices under schedules that define one.

    Idempotent per invoice per as_of month: a second run in the same month
    finds its own line and skips, rather than stacking fees silently.
    """
    parse_date(as_of, field="as_of")
    month = as_of[:7]
    created: list[Row] = []
    with repo.store.transaction():
        overdue = repo.store.query(
            "SELECT i.id, i.balance_cents, s.late_fee_basis_points FROM invoices i"
            " JOIN fee_schedules s ON s.id = i.fee_schedule_id"
            " WHERE i.status IN ('issued','part-paid','overdue') AND i.due_on < ?"
            " AND i.balance_cents > 0 AND s.late_fee_basis_points > 0 ORDER BY i.id",
            (as_of,),
        )
        for invoice in overdue:
            marker = f"Late fee {month}"
            existing = repo.store.query_one(
                "SELECT id FROM invoice_lines WHERE invoice_id = ? AND description = ?"
                " AND status = 'active'",
                (int(invoice["id"]), marker),
            )
            if existing is not None:
                continue
            fee = percent_cents(int(invoice["balance_cents"]),
                                int(invoice["late_fee_basis_points"]))
            if fee <= 0:
                continue
            # Issued invoices accept lines through the domain path only.
            repo.store.execute(
                "UPDATE invoices SET status = 'issued' WHERE id = ? AND status = 'overdue'",
                (int(invoice["id"]),),
            )
            line = add_invoice_line(repo, int(invoice["id"]), description=marker,
                                    quantity=1, unit_cents=fee, actor=actor, at=at)
            sync_invoice_status(repo, int(invoice["id"]),
                                 actor=actor, at=at, as_of=as_of)
            created.append(line)
    return created


def arrears(repo: Repository, *, as_of: str) -> list[Row]:
    """Open balances past due, oldest first, with days overdue."""
    parse_date(as_of, field="as_of")
    return repo.store.query(
        "SELECT i.id AS invoice_id, i.description, i.due_on, i.balance_cents,"
        " CAST(julianday(?) - julianday(i.due_on) AS INTEGER) AS days_overdue,"
        " t.name AS team_name, p.full_name AS player_name"
        " FROM invoices i LEFT JOIN teams t ON t.id = i.team_id"
        " LEFT JOIN players p ON p.id = i.player_id"
        " WHERE i.status IN ('issued','part-paid','overdue')"
        " AND i.balance_cents > 0 AND i.due_on < ?"
        " ORDER BY i.due_on, i.id",
        (as_of, as_of),
    )
