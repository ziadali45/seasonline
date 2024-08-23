"""Season fees closeout: what still blocks archiving on money.

The lifecycle archive gate already refuses on unsettled fees; this
view names the blockers behind that number -- open balance, overdue
invoices, draft invoices never issued, and unallocated payments --
so the operator can clear them one by one instead of guessing.
"""

from __future__ import annotations

from datetime import date

from seasonline.domain_season import season_facts
from seasonline.fees_rollup import season_fee_rollup
from seasonline.repository import Repository
from seasonline.sql_shapes import OPEN_INVOICE_SQL, UNALLOCATED_PAYMENTS
from seasonline.timeutil import as_of_date


def _closeout_counts(repo: Repository, season_id: int,
                     closeout_day: date) -> dict[str, object]:
    """Invoice counts and unallocated payments for the closeout."""
    counts = repo.store.query_one(
        "SELECT"
        " SUM(" + OPEN_INVOICE_SQL + " AND balance_cents > 0)"
        "     AS open_invoices,"
        " SUM(" + OPEN_INVOICE_SQL
        + " AND balance_cents > 0 AND due_on < ?) AS overdue_invoices,"
        " SUM(status = 'draft') AS draft_invoices,"
        " SUM(status = 'written-off') AS written_off_invoices,"
        " COALESCE(SUM(CASE WHEN status = 'written-off'"
        "              THEN total_cents ELSE 0 END), 0) AS written_off_cents"
        " FROM invoices WHERE season_id = ?",
        (closeout_day.isoformat(), season_id)) or {}
    unallocated = repo.store.scalar_int(
        UNALLOCATED_PAYMENTS
        + " AND (invoice_id IN (SELECT id FROM invoices"
        "        WHERE season_id = ?)"
        "      OR team_id IN (SELECT t.id FROM teams t"
        "                     JOIN divisions d ON d.id = t.division_id"
        "                     WHERE d.season_id = ?))",
        (season_id, season_id))
    return {**counts, "unallocated_payments_cents": unallocated}


def _ledger_reconciliation(repo: Repository,
                           season_id: int) -> dict[str, int]:
    """Ledger identities: billed, paid, credited, balance, drift.

    Invoice totals must reconcile against allocations, credit
    notes and applied write-offs; every drift is exact cents,
    never rounded away, because a closeout that hides a cent
    hides the payment that cent belongs to.
    """
    live = "status NOT IN ('draft','void')"
    invoice_sums = ", ".join(
        f"COALESCE(SUM(CASE WHEN {live} THEN {column} ELSE 0 END), 0)"
        f" AS {alias}"
        for column, alias in (("total_cents", "billed_cents"),
                              ("paid_cents", "paid_cents"),
                              ("credited_cents", "credited_cents"),
                              ("balance_cents", "balance_cents")))
    joined = (" JOIN invoices i ON i.id = {alias}.invoice_id"
              " WHERE i.season_id = ? AND {condition}")
    subqueries = ", ".join(
        f"(SELECT {aggregate} FROM {table} {alias}"
        + joined.format(alias=alias, condition=condition)
        + f") AS {name}"
        for aggregate, table, alias, condition, name in (
            ("COALESCE(SUM(a.amount_cents), 0)", "allocations", "a",
             "a.status = 'active'", "allocations_cents"),
            ("COALESCE(SUM(c.applied_cents), 0)", "credit_notes", "c",
             "c.status = 'applied'", "credit_notes_cents"),
            ("COALESCE(SUM(w.amount_cents), 0)", "write_off_requests", "w",
             "w.status = 'applied'", "applied_write_off_cents"),
            ("COUNT(*)", "write_off_requests", "w",
             "w.status IN ('requested','approved')",
             "pending_write_off_requests"),
            ("COALESCE(SUM(w.amount_cents), 0)", "write_off_requests", "w",
             "w.status IN ('requested','approved')",
             "pending_write_off_cents")))
    ledger = repo.store.query_one(
        f"SELECT {invoice_sums}, {subqueries}"
        " FROM invoices WHERE season_id = ?",
        (season_id,) * 6) or {}
    billed = int(ledger.get("billed_cents") or 0)
    paid = int(ledger.get("paid_cents") or 0)
    credited = int(ledger.get("credited_cents") or 0)
    balance = int(ledger.get("balance_cents") or 0)
    return {
        "billed_cents": billed, "paid_cents": paid,
        "credited_cents": credited, "balance_cents": balance,
        "invoice_drift_cents": billed - paid - credited - balance,
        "allocation_drift_cents": paid - int(
            ledger.get("allocations_cents") or 0),
        "credit_drift_cents": credited - int(
            ledger.get("credit_notes_cents") or 0),
        "applied_write_off_cents": int(
            ledger.get("applied_write_off_cents") or 0),
        "pending_write_off_requests": int(
            ledger.get("pending_write_off_requests") or 0),
        "pending_write_off_cents": int(
            ledger.get("pending_write_off_cents") or 0)}


def _closeout_blockers(open_balance_cents: int,
                       counts: dict[str, object],
                       reconciliation: dict[str, int]) -> list[str]:
    """Closeout blockers in the order an operator clears them."""
    blockers: list[str] = []
    if open_balance_cents:
        blockers.append(f"unsettled_fees_cents:{open_balance_cents}")
    if int(str(counts.get("draft_invoices") or 0)):
        blockers.append(f"draft_invoices:{counts['draft_invoices']}")
    unallocated = int(str(counts["unallocated_payments_cents"]))
    if unallocated:
        blockers.append(f"unallocated_payments_cents:{unallocated}")
    if reconciliation["pending_write_off_requests"]:
        blockers.append(
            f"pending_write_off_cents:"
            f"{reconciliation['pending_write_off_cents']}")
    for drift_key in ("invoice_drift_cents", "allocation_drift_cents",
                      "credit_drift_cents"):
        if reconciliation[drift_key]:
            blockers.append(f"{drift_key}:{reconciliation[drift_key]}")
    return blockers


def season_fees_closeout(repo: Repository, *, season_id: int,
                         as_of: str) -> dict[str, object]:
    """Money blockers for closing a season, reconciled to the roll-up."""
    closeout_day = as_of_date(as_of)
    rollup = season_fee_rollup(repo, season_id=season_id,
                               as_of=closeout_day.isoformat())
    counts = _closeout_counts(repo, season_id, closeout_day)
    reconciliation = _ledger_reconciliation(repo, season_id)
    facts = season_facts(repo, season_id)
    blockers = _closeout_blockers(facts.open_balance_cents, counts,
                                  reconciliation)
    return {"season_id": season_id, "as_of": closeout_day.isoformat(),
            "season_totals": rollup["season_totals"],
            "open_balance_cents": facts.open_balance_cents,
            "open_invoices": int(str(counts.get("open_invoices") or 0)),
            "overdue_invoices": int(
                str(counts.get("overdue_invoices") or 0)),
            "draft_invoices": int(str(counts.get("draft_invoices") or 0)),
            "written_off_invoices": int(
                str(counts.get("written_off_invoices") or 0)),
            "written_off_cents": int(
                str(counts.get("written_off_cents") or 0)),
            "unallocated_payments_cents": counts[
                "unallocated_payments_cents"],
            "reconciliation": reconciliation,
            "blockers": blockers, "fees_settled": not blockers}
