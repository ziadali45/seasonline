"""Fees: invoice generation, payments, allocation, credits, arrears.

Invoice totals are derived from lines; paid/credited/balance are derived
from allocations and applied credit notes, recomputed in the same
transaction as every money movement.  Payments allocate FIFO to the oldest
open invoice unless the operator names one.  Over-allocation and allocating
to a void invoice are refused -- money never silently clamps.
"""

from __future__ import annotations

from datetime import timedelta

from seasonline.errors import InputError, RefusalError, require_positive, require_status
from seasonline.money import split_cents, stored_balance_cents
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    APPROVED_SEASON_REGISTRATIONS,
    OPEN_INVOICE_STATUSES,
    SEASON_WHERE,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

OPEN_INVOICE = OPEN_INVOICE_STATUSES


def invoice_totals(repo: Repository, invoice_id: int) -> dict[str, int]:
    """Invoice money totals recomputed from source rows, read-only."""
    totals = repo.store.query_one("SELECT"
        " (SELECT COALESCE(SUM(amount_cents),0) FROM invoice_lines"
        "   WHERE invoice_id = ? AND status = 'active') AS total,"
        " (SELECT COALESCE(SUM(amount_cents),0) FROM allocations"
        "   WHERE invoice_id = ? AND status = 'active') AS paid,"
        " (SELECT COALESCE(SUM(applied_cents),0) FROM credit_notes"
        "   WHERE invoice_id = ? AND status = 'applied') AS credited",
        (invoice_id, invoice_id, invoice_id),) or {}
    total = int(totals.get("total") or 0)
    paid = int(totals.get("paid") or 0)
    credited = int(totals.get("credited") or 0)
    return {"total_cents": total, "paid_cents": paid,
            "credited_cents": credited, "balance_cents": total - paid - credited}


def refresh_invoice(repo: Repository, invoice_id: int, *, at: str) -> Row:
    repo.set_derived("invoice", invoice_id, invoice_totals(repo, invoice_id), at=at)
    return repo.get("invoice", invoice_id)


def sync_invoice_status(repo: Repository, invoice_id: int, *, actor: str, at: str,
                         as_of: str) -> Row:
    synced_invoice = refresh_invoice(repo, invoice_id, at=at)
    if synced_invoice["status"] in ("draft", "void", "written-off"):
        return synced_invoice
    sync_balance = stored_balance_cents(synced_invoice)
    paid = int(synced_invoice["paid_cents"] or 0) + int(synced_invoice["credited_cents"] or 0)
    sync_target = ("paid" if sync_balance <= 0 else "part-paid" if paid > 0
              else "overdue" if as_of > str(synced_invoice["due_on"]) else "issued")
    if sync_target != synced_invoice["status"]:
        return repo.domain_transition("invoice", invoice_id, sync_target, actor, at)
    return synced_invoice


def refresh_sponsor_invoiced(repo: Repository, sponsor_id: int, *, at: str) -> None:
    """Recompute a sponsor's invoiced total from its linked invoices.

    Draft and void invoices never counted; every issued state does,
    including written-off, because the sponsor was billed.  This is
    the one definition reconciliation recomputes against.
    """
    invoiced_total = repo.store.scalar_int("SELECT COALESCE(SUM(total_cents), 0) FROM invoices"
        " WHERE sponsor_id = ? AND status NOT IN ('draft', 'void')", (sponsor_id,))
    repo.set_derived("sponsor", sponsor_id, {"invoiced_cents": invoiced_total}, at=at)


def create_invoice(repo: Repository, *, season_id: int, issued_on: str, description: str,
    actor: str, at: str, team_id: int | None = None, player_id: int | None = None,
    sponsor_id: int | None = None, due_on: str | None = None,
    fee_schedule_id: int | None = None,) -> Row:
    create_issued = parse_date(issued_on, field="issued_on")
    if team_id is None and player_id is None and sponsor_id is None:
        raise InputError("invoice_party", "an invoice needs a team, a player or a sponsor")
    due = due_on
    if due is None:
        create_days = 30
        if fee_schedule_id is not None:
            create_invoice_schedule = repo.get("fee-schedule", fee_schedule_id)
            create_days = int(create_invoice_schedule["due_days"])
        due = (create_issued + timedelta(days=create_days)).isoformat()
    parse_date(due, field="due_on")
    if due < issued_on:
        raise InputError("invoice_due", "due date is before the issue date")
    return repo.create("invoice",
        {"season_id": season_id, "team_id": team_id, "player_id": player_id,
            "sponsor_id": sponsor_id, "fee_schedule_id": fee_schedule_id, "issued_on": issued_on,
            "due_on": due, "description": description,}, actor=actor, at=at, status="draft",
    )


@atomic("add_invoice_line")
def add_invoice_line(repo: Repository, invoice_id: int, *, description: str, quantity: int,
    unit_cents: int, actor: str, at: str,) -> Row:
    require_positive(quantity, "line_quantity", "quantity must be positive")
    add_line_invoice = repo.get("invoice", invoice_id)
    require_status(add_line_invoice, ("draft", "issued", "part-paid", "overdue"),
        "invoice_not_editable", "invoice",)
    add_line = repo.create("invoice-line",
        {"invoice_id": invoice_id, "description": description,
         "quantity": quantity, "unit_cents": unit_cents}, actor=actor, at=at, status="active",)
    repo.set_derived("invoice-line", int(add_line["id"]),
                     {"amount_cents": quantity * unit_cents}, at=at)
    refresh_invoice(repo, invoice_id, at=at)
    if add_line_invoice.get("sponsor_id") is not None:
        refresh_sponsor_invoiced(repo, int(add_line_invoice["sponsor_id"]), at=at)
    return repo.get("invoice-line", int(add_line["id"]))


@atomic("issue_invoice", as_of=True)
def issue_invoice(repo: Repository, invoice_id: int, *, actor: str, at: str, as_of: str) -> Row:
    issue_issued_invoice = refresh_invoice(repo, invoice_id, at=at)
    require_status(issue_issued_invoice, ("draft",), "invoice_not_draft", "invoice")
    if int(issue_issued_invoice["total_cents"] or 0) <= 0:
        raise RefusalError("invoice_empty", "cannot issue an invoice with no value")
    repo.domain_transition("invoice", invoice_id, "issued", actor, at)
    issue_issued_row = sync_invoice_status(repo, invoice_id, actor=actor, at=at,
                                     as_of=as_of)  # issued sponsor row
    if issue_issued_row.get("sponsor_id") is not None:
        refresh_sponsor_invoiced(repo, int(issue_issued_row["sponsor_id"]), at=at)
    return issue_issued_row


def issue_schedule_invoice(repo: Repository, schedule: Row, *, party_name: str, shares: list[int],
    description: str, line_label: str, issued_on: str, actor: str, at: str,
    team_id: int | None = None, player_id: int | None = None) -> Row:
    """Create, line and issue one schedule invoice from exact shares.

    Shared by the full fee run and mid-season proration so instalment
    lines, zero-share skipping and issuing cannot drift apart.
    """
    invoice = create_invoice(repo, season_id=int(schedule["season_id"]),
        fee_schedule_id=int(schedule["id"]), issued_on=issued_on,
        description=f"{description} - {party_name}", actor=actor, at=at,
        team_id=team_id, player_id=player_id)
    for issue_index, issue_share in enumerate(shares, start=1):
        if issue_share:
            add_invoice_line(repo, int(invoice["id"]), quantity=1, unit_cents=issue_share,
                description=f"{line_label} {issue_index}/{len(shares)}", actor=actor, at=at)
    return issue_invoice(repo, int(invoice["id"]), actor=actor, at=at, as_of=issued_on)


# Party kind -> (invoice column, party query).  Team and player fee runs
# share one generation path; adding a party kind is a row here.
_PARTIES = {"team": ("team_id",
        "SELECT t.id, t.name FROM teams t JOIN divisions d"
        " ON d.id = t.division_id"
        + SEASON_WHERE + " AND t.status = 'active' ORDER BY t.name",),
    "player": ("player_id",
        "SELECT DISTINCT p.id, p.full_name AS name FROM players p"
        " JOIN registrations r ON r.player_id = p.id" + APPROVED_SEASON_REGISTRATIONS +
        " ORDER BY p.full_name",),}


@atomic("_generate_fees")
def _generate_fees(repo: Repository, *, fee_schedule_id: int, issued_on: str,
    actor: str, at: str, applies_to: str,) -> list[Row]:
    """Invoice every party of one kind under a generated_schedule, once each.

    Regenerating skips parties already invoiced under this generated_schedule rather
    than double-charging them; the whole run is one transaction.
    """
    parse_date(issued_on, field="issued_on")
    generate_column, generate_party_sql = _PARTIES[applies_to]  # closed table, never caller text
    generated_schedule = repo.get("fee-schedule", fee_schedule_id)
    require_status(generated_schedule, ("active",), "schedule_not_active", "fee generated_schedule")
    if generated_schedule["applies_to"] != applies_to:
        raise RefusalError(f"schedule_not_{applies_to}",
            f"schedule does not apply to {applies_to}s",)
    generate_season_id = int(generated_schedule["season_id"])
    generate_parties = repo.store.query(generate_party_sql, (generate_season_id,))
    generate_invoiced = {int(generate_row[generate_column])
        for generate_row in repo.store.query(f"SELECT DISTINCT {generate_column} FROM invoices"
            " WHERE fee_schedule_id = ? AND status != 'void'"
            f" AND {generate_column} IS NOT NULL", (fee_schedule_id,),
        )}
    shares = split_cents(int(generated_schedule["amount_cents"]),
                         int(generated_schedule["instalments"]))
    return [issue_schedule_invoice(
            repo, generated_schedule, party_name=str(party["name"]), shares=shares,
            description=str(generated_schedule["name"]),
            line_label=f"{generated_schedule['name']} instalment",
            issued_on=issued_on, actor=actor, at=at,
            team_id=int(party["id"]) if generate_column == "team_id" else None,
            player_id=int(party["id"]) if generate_column == "player_id" else None)
        for party in generate_parties if int(party["id"]) not in generate_invoiced]


def generate_team_fees(repo: Repository, *, fee_schedule_id: int, issued_on: str,
    actor: str, at: str,) -> list[Row]:
    """Invoice every active team in the schedule's season, once."""
    return _generate_fees(repo, fee_schedule_id=fee_schedule_id, issued_on=issued_on,
        actor=actor, at=at, applies_to="team",)


def generate_player_fees(repo: Repository, *, fee_schedule_id: int, issued_on: str,
    actor: str, at: str,) -> list[Row]:
    """Invoice every approved player in the schedule's season, once."""
    return _generate_fees(repo, fee_schedule_id=fee_schedule_id, issued_on=issued_on,
        actor=actor, at=at, applies_to="player",)
