"""Fees: invoice generation, payments, allocation, credits, arrears.

Invoice totals are derived from lines; paid/credited/balance are derived
from allocations and applied credit notes, recomputed in the same
transaction as every money movement.  Payments allocate FIFO to the oldest
open invoice unless the operator names one.  Over-allocation and allocating
to a void invoice are refused -- money never silently clamps.
"""

from __future__ import annotations

from datetime import timedelta

from seasonline.errors import InputError, RefusalError, require_status
from seasonline.money import split_cents
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date

OPEN_INVOICE = ("issued", "part-paid", "overdue")


def refresh_invoice(repo: Repository, invoice_id: int, *, at: str) -> Row:
    totals = repo.store.query_one(
        "SELECT"
        " (SELECT COALESCE(SUM(amount_cents),0) FROM invoice_lines"
        "   WHERE invoice_id = ? AND status = 'active') AS total,"
        " (SELECT COALESCE(SUM(amount_cents),0) FROM allocations"
        "   WHERE invoice_id = ? AND status = 'active') AS paid,"
        " (SELECT COALESCE(SUM(applied_cents),0) FROM credit_notes"
        "   WHERE invoice_id = ? AND status = 'applied') AS credited",
        (invoice_id, invoice_id, invoice_id),
    ) or {}
    total = int(totals.get("total") or 0)
    paid = int(totals.get("paid") or 0)
    credited = int(totals.get("credited") or 0)
    balance = total - paid - credited
    repo.set_derived(
        "invoice", invoice_id,
        {"total_cents": total, "paid_cents": paid,
         "credited_cents": credited, "balance_cents": balance},
        at=at,
    )
    return repo.get("invoice", invoice_id)


def sync_invoice_status(repo: Repository, invoice_id: int, *, actor: str, at: str,
                         as_of: str) -> Row:
    invoice = refresh_invoice(repo, invoice_id, at=at)
    if invoice["status"] in ("draft", "void", "written-off"):
        return invoice
    balance = int(invoice["balance_cents"] or 0)
    paid = int(invoice["paid_cents"] or 0) + int(invoice["credited_cents"] or 0)
    if balance <= 0:
        target = "paid"
    elif paid > 0:
        target = "part-paid"
    elif as_of > str(invoice["due_on"]):
        target = "overdue"
    else:
        target = "issued"
    if target != invoice["status"]:
        return repo.domain_transition("invoice", invoice_id, target, actor, at)
    return invoice


def create_invoice(
    repo: Repository, *, season_id: int, issued_on: str, description: str,
    actor: str, at: str, team_id: int | None = None, player_id: int | None = None,
    due_on: str | None = None, fee_schedule_id: int | None = None,
) -> Row:
    issued = parse_date(issued_on, field="issued_on")
    if team_id is None and player_id is None:
        raise InputError("invoice_party", "an invoice needs a team or a player")
    due = due_on
    if due is None:
        days = 30
        if fee_schedule_id is not None:
            schedule = repo.get("fee-schedule", fee_schedule_id)
            days = int(schedule["due_days"])
        due = (issued + timedelta(days=days)).isoformat()
    parse_date(due, field="due_on")
    if due < issued_on:
        raise InputError("invoice_due", "due date is before the issue date")
    return repo.create(
        "invoice",
        {
            "season_id": season_id, "team_id": team_id, "player_id": player_id,
            "fee_schedule_id": fee_schedule_id, "issued_on": issued_on,
            "due_on": due, "description": description,
        },
        actor=actor, at=at, status="draft",
    )


def add_invoice_line(
    repo: Repository, invoice_id: int, *, description: str, quantity: int,
    unit_cents: int, actor: str, at: str,
) -> Row:
    if quantity <= 0:
        raise InputError("line_quantity", "quantity must be positive")
    with repo.store.transaction():
        invoice = repo.get("invoice", invoice_id)
        require_status(
            invoice, ("draft", "issued", "part-paid", "overdue"),
            "invoice_not_editable", "invoice",
        )
        line = repo.create(
            "invoice-line",
            {"invoice_id": invoice_id, "description": description,
             "quantity": quantity, "unit_cents": unit_cents},
            actor=actor, at=at, status="active",
        )
        repo.set_derived("invoice-line", int(line["id"]),
                         {"amount_cents": quantity * unit_cents}, at=at)
        refresh_invoice(repo, invoice_id, at=at)
        return repo.get("invoice-line", int(line["id"]))


def issue_invoice(repo: Repository, invoice_id: int, *, actor: str, at: str,
                  as_of: str) -> Row:
    parse_date(as_of, field="as_of")
    with repo.store.transaction():
        invoice = refresh_invoice(repo, invoice_id, at=at)
        require_status(invoice, ("draft",), "invoice_not_draft", "invoice")
        if int(invoice["total_cents"] or 0) <= 0:
            raise RefusalError("invoice_empty", "cannot issue an invoice with no value")
        repo.domain_transition("invoice", invoice_id, "issued", actor, at)
        return sync_invoice_status(repo, invoice_id, actor=actor, at=at, as_of=as_of)


# Party kind -> (invoice column, party query).  Team and player fee runs
# share one generation path; adding a party kind is a row here.
_PARTIES = {
    "team": (
        "team_id",
        "SELECT t.id, t.name FROM teams t JOIN divisions d"
        " ON d.id = t.division_id"
        " WHERE d.season_id = ? AND t.status = 'active' ORDER BY t.name",
    ),
    "player": (
        "player_id",
        "SELECT DISTINCT p.id, p.full_name AS name FROM players p"
        " JOIN registrations r ON r.player_id = p.id"
        " WHERE r.season_id = ? AND r.status = 'approved'"
        " ORDER BY p.full_name",
    ),
}


def _generate_fees(
    repo: Repository, *, fee_schedule_id: int, issued_on: str,
    actor: str, at: str, applies_to: str,
) -> list[Row]:
    """Invoice every party of one kind under a schedule, once each.

    Regenerating skips parties already invoiced under this schedule rather
    than double-charging them; the whole run is one transaction.
    """
    parse_date(issued_on, field="issued_on")
    column, party_sql = _PARTIES[applies_to]
    with repo.store.transaction():
        schedule = repo.get("fee-schedule", fee_schedule_id)
        require_status(schedule, ("active",), "schedule_not_active",
                       "fee schedule")
        if schedule["applies_to"] != applies_to:
            raise RefusalError(
                f"schedule_not_{applies_to}",
                f"schedule does not apply to {applies_to}s",
            )
        season_id = int(schedule["season_id"])
        parties = repo.store.query(party_sql, (season_id,))
        invoiced = {
            int(row[column])
            for row in repo.store.query(
                f"SELECT DISTINCT {column} FROM invoices"
                " WHERE fee_schedule_id = ? AND status != 'void'"
                f" AND {column} IS NOT NULL",
                (fee_schedule_id,),
            )
        }
        shares = split_cents(int(schedule["amount_cents"]),
                             int(schedule["instalments"]))
        created: list[Row] = []
        for party in parties:
            if int(party["id"]) in invoiced:
                continue
            invoice = create_invoice(
                repo, season_id=season_id,
                fee_schedule_id=fee_schedule_id, issued_on=issued_on,
                description=f"{schedule['name']} - {party['name']}",
                actor=actor, at=at,
                team_id=int(party["id"]) if column == "team_id" else None,
                player_id=int(party["id"]) if column == "player_id" else None,
            )
            for index, share in enumerate(shares, start=1):
                add_invoice_line(
                    repo, int(invoice["id"]),
                    description=(
                        f"{schedule['name']} instalment {index}/{len(shares)}"
                    ),
                    quantity=1, unit_cents=share, actor=actor, at=at,
                )
            created.append(issue_invoice(repo, int(invoice["id"]),
                                         actor=actor, at=at,
                                         as_of=issued_on))
        return created


def generate_team_fees(
    repo: Repository, *, fee_schedule_id: int, issued_on: str,
    actor: str, at: str,
) -> list[Row]:
    """Invoice every active team in the schedule's season, once."""
    return _generate_fees(
        repo, fee_schedule_id=fee_schedule_id, issued_on=issued_on,
        actor=actor, at=at, applies_to="team",
    )


def generate_player_fees(
    repo: Repository, *, fee_schedule_id: int, issued_on: str,
    actor: str, at: str,
) -> list[Row]:
    """Invoice every approved player in the schedule's season, once."""
    return _generate_fees(
        repo, fee_schedule_id=fee_schedule_id, issued_on=issued_on,
        actor=actor, at=at, applies_to="player",
    )
