"""Season fees closeout: what still blocks archiving on money.

The lifecycle archive gate already refuses on unsettled fees; this
view names the blockers behind that number -- open balance, overdue
invoices, draft invoices never issued, and unallocated payments --
so the operator can clear them one by one instead of guessing.
"""

from __future__ import annotations

from seasonline.domain_season import season_facts
from seasonline.fees_rollup import season_fee_rollup
from seasonline.repository import Repository
from seasonline.timeutil import parse_date


def season_fees_closeout(
    repo: Repository, *, season_id: int, as_of: str) -> dict[str, object]:
    """Money blockers for closing a season, reconciled to the roll-up."""
    parse_date(as_of, field="as_of")
    rollup = season_fee_rollup(repo, season_id=season_id, as_of=as_of)
    counts = repo.store.query_one(
        "SELECT"
        " SUM(status IN ('issued','part-paid','overdue')"
        "     AND balance_cents > 0) AS open_invoices,"
        " SUM(status IN ('issued','part-paid','overdue')"
        "     AND balance_cents > 0 AND due_on < ?) AS overdue_invoices,"
        " SUM(status = 'draft') AS draft_invoices,"
        " SUM(status = 'written-off') AS written_off_invoices,"
        " COALESCE(SUM(CASE WHEN status = 'written-off'"
        "              THEN total_cents ELSE 0 END), 0) AS written_off_cents"
        " FROM invoices WHERE season_id = ?", (as_of, season_id)) or {}
    unallocated = repo.store.scalar_int(
        "SELECT COALESCE(SUM(unallocated_cents), 0) FROM payments"
        " WHERE status IN ('received','part-allocated')"
        " AND (invoice_id IN (SELECT id FROM invoices WHERE season_id = ?)"
        "      OR team_id IN (SELECT t.id FROM teams t"
        "                     JOIN divisions d ON d.id = t.division_id"
        "                     WHERE d.season_id = ?))",
        (season_id, season_id))
    facts = season_facts(repo, season_id)
    blockers: list[str] = []
    if facts.open_balance_cents:
        blockers.append(f"unsettled_fees_cents:{facts.open_balance_cents}")
    if int(counts.get("draft_invoices") or 0):
        blockers.append(f"draft_invoices:{counts['draft_invoices']}")
    if unallocated:
        blockers.append(f"unallocated_payments_cents:{unallocated}")
    totals = rollup["season_totals"]
    return {"season_id": season_id, "as_of": as_of,
            "season_totals": totals,
            "open_balance_cents": facts.open_balance_cents,
            "open_invoices": int(counts.get("open_invoices") or 0),
            "overdue_invoices": int(counts.get("overdue_invoices") or 0),
            "draft_invoices": int(counts.get("draft_invoices") or 0),
            "written_off_invoices": int(
                counts.get("written_off_invoices") or 0),
            "written_off_cents": int(counts.get("written_off_cents") or 0),
            "unallocated_payments_cents": unallocated,
            "blockers": blockers, "fees_settled": not blockers}
