"""Live sponsor board: package, invoiced and paid per sponsor.

Reads stored sponsor rows and their linked invoices in two batched
queries.  Paid totals come from active allocations on sponsor
invoices, so the reconciliation engine judges the same money the
ledger holds; category conflicts read ``package_name`` as the
exclusive category for sponsors whose window covers ``as_of``.
Nothing here writes.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.sponsorship import (
    SponsorDeal,
    exclusivity_conflicts,
    invoiced_reconciliation,
)
from seasonline.timeutil import parse_date

SponsorBoard = dict[str, object]


def sponsor_board(repo: Repository, *, as_of: str) -> SponsorBoard:
    """Reconciliation and exclusivity board for every live sponsor.

    Prospect and archived sponsors are excluded; a sponsor with no
    package amount still appears with its invoiced total, because
    billing without a package is exactly what the board must show.
    Sponsors without a coverage window cannot conflict and are
    named in ``undated`` rather than silently treated as clear.
    """
    board_day = parse_date(as_of, field="as_of").isoformat()
    sponsor_rows = repo.store.query(
        "SELECT id, name, package_name, amount_cents, starts_on, ends_on,"
        " invoiced_cents, status FROM sponsors"
        " WHERE status IN ('active', 'expired') ORDER BY name, id", ())
    if not sponsor_rows:
        raise RefusalError("sponsor_board_empty",
                           "no active or expired sponsors to report")
    paid_rows = repo.store.query(
        "SELECT i.sponsor_id, COALESCE(SUM(a.amount_cents), 0) AS paid_cents"
        " FROM invoices i JOIN allocations a ON a.invoice_id = i.id"
        " AND a.status = 'active' WHERE i.sponsor_id IS NOT NULL"
        " GROUP BY i.sponsor_id", ())
    paid_by_sponsor = {int(row["sponsor_id"]): int(row["paid_cents"])
                       for row in paid_rows}
    board_sponsors: list[dict[str, object]] = []
    dated_deals: list[SponsorDeal] = []
    undated_names: list[str] = []
    for sponsor_row in sponsor_rows:
        sponsor_id = int(sponsor_row["id"])
        package_cents = int(sponsor_row["amount_cents"] or 0)
        invoiced_cents = int(sponsor_row["invoiced_cents"] or 0)
        paid_cents = paid_by_sponsor.get(sponsor_id, 0)
        reconciliation = (invoiced_reconciliation(
            package_cents, invoiced_cents, paid_cents)
            if package_cents > 0 else None)
        board_sponsors.append({
            "sponsor_id": sponsor_id, "sponsor": sponsor_row["name"],
            "package": sponsor_row["package_name"],
            "status": sponsor_row["status"],
            "package_cents": package_cents,
            "invoiced_cents": invoiced_cents, "paid_cents": paid_cents,
            "uninvoiced_cents": (reconciliation.reconciliation_uninvoiced_cents
                                 if reconciliation else None),
            "outstanding_cents": (
                reconciliation.reconciliation_outstanding_cents
                if reconciliation else invoiced_cents - paid_cents),
            "reconciliation_status": (reconciliation.reconciliation_status
                                      if reconciliation else "no_package")})
        if sponsor_row["starts_on"] and sponsor_row["ends_on"]:
            dated_deals.append(SponsorDeal(
                deal_sponsor=str(sponsor_row["name"]),
                deal_category=str(sponsor_row["package_name"] or "general"),
                deal_rights=(), deal_starts_on=str(sponsor_row["starts_on"]),
                deal_ends_on=str(sponsor_row["ends_on"])))
        if not (sponsor_row["starts_on"] and sponsor_row["ends_on"]):
            undated_names.append(str(sponsor_row["name"]))
    board_totals = {
        "package_cents": sum(int(row["amount_cents"] or 0)
                             for row in sponsor_rows),
        "invoiced_cents": sum(int(row["invoiced_cents"] or 0)
                              for row in sponsor_rows),
        "paid_cents": sum(paid_by_sponsor.get(int(row["id"]), 0)
                          for row in sponsor_rows)}
    return {"as_of": board_day, "sponsors": board_sponsors,
            "sponsor_count": len(board_sponsors), **board_totals,
            "exclusivity_conflicts": list(exclusivity_conflicts(dated_deals)),
            "undated": undated_names}
