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
from seasonline.sponsor_recognition import AgeingLine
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
        raise RefusalError("sponsor_board_empty", "no active or expired sponsors to report")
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
        reconciliation = (invoiced_reconciliation(package_cents, invoiced_cents, paid_cents)
            if package_cents > 0 else None)
        board_sponsors.append({"sponsor_id": sponsor_id, "sponsor": sponsor_row["name"],
            "package": sponsor_row["package_name"], "status": sponsor_row["status"],
            "package_cents": package_cents,
            "invoiced_cents": invoiced_cents, "paid_cents": paid_cents,
            "uninvoiced_cents": (reconciliation.reconciliation_uninvoiced_cents
                                 if reconciliation else None), "outstanding_cents": (
                reconciliation.reconciliation_outstanding_cents
                if reconciliation else invoiced_cents - paid_cents),
            "reconciliation_status": (reconciliation.reconciliation_status
                                      if reconciliation else "no_package")})
        if sponsor_row["starts_on"] and sponsor_row["ends_on"]:
            dated_deals.append(SponsorDeal(deal_sponsor=str(sponsor_row["name"]),
                deal_category=str(sponsor_row["package_name"] or "general"),
                deal_rights=(), deal_starts_on=str(sponsor_row["starts_on"]),
                deal_ends_on=str(sponsor_row["ends_on"])))
        if not (sponsor_row["starts_on"] and sponsor_row["ends_on"]):
            undated_names.append(str(sponsor_row["name"]))
    board_totals = {"package_cents": sum(int(row["amount_cents"] or 0)
                             for row in sponsor_rows),
        "invoiced_cents": sum(int(row["invoiced_cents"] or 0)
                              for row in sponsor_rows),
        "paid_cents": sum(paid_by_sponsor.get(int(row["id"]), 0)
                          for row in sponsor_rows)}
    return {"as_of": board_day, "sponsors": board_sponsors,
            "sponsor_count": len(board_sponsors), **board_totals,
            "exclusivity_conflicts": list(exclusivity_conflicts(dated_deals)),
            "undated": undated_names}


def _sponsor_money_rows(repo: Repository) -> list[dict[str, object]]:
    """Live sponsors with package, invoiced, paid and window facts."""
    money_rows = repo.store.query(
        "SELECT id, name, amount_cents, starts_on, ends_on, invoiced_cents"
        " FROM sponsors WHERE status IN ('active', 'expired')"
        " ORDER BY name, id", ())
    money_paid = {int(row["sponsor_id"]): int(row["paid_cents"])
                  for row in repo.store.query("SELECT i.sponsor_id,"
                      " COALESCE(SUM(a.amount_cents), 0) AS paid_cents"
                      " FROM invoices i JOIN allocations a"
                      " ON a.invoice_id = i.id AND a.status = 'active'"
                      " WHERE i.sponsor_id IS NOT NULL"
                      " GROUP BY i.sponsor_id", ())}
    return [{"sponsor_id": int(row["id"]), "sponsor": row["name"],
             "package_cents": int(row["amount_cents"] or 0),
             "invoiced_cents": int(row["invoiced_cents"] or 0),
             "paid_cents": money_paid.get(int(row["id"]), 0), "starts_on": row["starts_on"] or "",
             "ends_on": row["ends_on"] or ""} for row in money_rows]


def sponsor_recognition_board(repo: Repository, *, as_of: str,
                              tolerance_bp: int = 500) -> dict[str, object]:
    """Invoiced vs paid vs recognised per dated sponsor package.

    Undated or package-less sponsors cannot recognise revenue and
    are named in ``unrecognised`` rather than judged on a window
    nobody recorded; the exceptions board still sees their cash.
    """
    from seasonline.sponsor_recognition import (
        recognition_schedule,
        sponsor_recognition,
    )

    recognition_day = parse_date(as_of, field="as_of").isoformat()
    recognition_rows = _sponsor_money_rows(repo)
    if not recognition_rows:
        raise RefusalError("recognition_board_empty", "no active or expired sponsors to report")
    recognition_sponsors: list[dict[str, object]] = []
    recognition_skipped: list[str] = []
    for recognition_row in recognition_rows:
        if not (recognition_row["package_cents"]
                and recognition_row["starts_on"]
                and recognition_row["ends_on"]):
            recognition_skipped.append(str(recognition_row["sponsor"]))
            continue
        recognition = sponsor_recognition(int(str(recognition_row["package_cents"])),
            int(str(recognition_row["invoiced_cents"])), int(str(recognition_row["paid_cents"])),
            starts_on=str(recognition_row["starts_on"]),
            ends_on=str(recognition_row["ends_on"]), as_of=recognition_day,
            tolerance_bp=tolerance_bp)
        recognition_sponsors.append({"sponsor": recognition_row["sponsor"],
            "package_cents": recognition.recognition_package_cents,
            "invoiced_cents": recognition.recognition_invoiced_cents,
            "paid_cents": recognition.recognition_paid_cents,
            "recognised_cents": recognition.recognition_recognised_cents,
            "deferred_cents": recognition.recognition_deferred_cents,
            "invoiced_gap_cents": recognition.recognition_invoiced_gap_cents,
            "paid_gap_cents": recognition.recognition_paid_gap_cents,
            "verdict": recognition.recognition_verdict, "schedule": [{
                "month_start": month.month_start.isoformat(),
                "days_covered": month.month_days_covered,
                "recognised_cents": month.month_recognised_cents,
                "cumulative_cents": month.month_cumulative_cents, "cumulative_basis_points":
                    month.month_cumulative_basis_points}
                for month in recognition_schedule(int(str(recognition_row["package_cents"])),
                    starts_on=str(recognition_row["starts_on"]),
                    ends_on=str(recognition_row["ends_on"]))]})
    return {"as_of": recognition_day, "tolerance_basis_points": tolerance_bp,
            "sponsors": recognition_sponsors, "unrecognised": recognition_skipped,
            "recognised_cents": sum(int(str(row["recognised_cents"]))
                for row in recognition_sponsors), "deferred_cents": sum(
                int(str(row["deferred_cents"]))
                for row in recognition_sponsors),
            "cash_forecast": _cash_forecast_rows(recognition_rows, recognition_day),
            "deferred_summary": _deferred_summary_row(recognition_rows, recognition_day),
            "renewal_risk": _renewal_risk_rows(recognition_rows,
                                               recognition_day),
            "coverage": _coverage_rows(recognition_rows)}



def _coverage_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Billing and cash coverage per priced sponsor package."""
    from seasonline.sponsor_recognition import package_coverage_lines

    priced = [row for row in rows if row["package_cents"]]
    if not priced:
        return []
    return [{"sponsor": row.coverage_sponsor,
             "package_cents": row.coverage_package_cents,
             "invoiced_basis_points": row.coverage_invoiced_basis_points,
             "paid_basis_points": row.coverage_paid_basis_points,
             "unbilled_cents": row.coverage_unbilled_cents,
             "unpaid_cents": row.coverage_unpaid_cents,
             "verdict": row.coverage_verdict}
            for row in package_coverage_lines(
                [(str(row["sponsor"]), int(str(row["package_cents"])),
                  int(str(row["invoiced_cents"])),
                  int(str(row["paid_cents"]))) for row in priced])]


def _renewal_risk_rows(rows: list[dict[str, object]],
                       as_of: str) -> list[dict[str, object]]:
    """Renewal exposure for dated packages expiring soon."""
    from seasonline.sponsor_recognition import renewal_risk_lines

    dated = [row for row in rows if row["package_cents"] and row["ends_on"]]
    if not dated:
        return []
    return [{"sponsor": row.renewal_sponsor,
             "package_cents": row.renewal_package_cents,
             "paid_cents": row.renewal_paid_cents,
             "days_left": row.renewal_days_left,
             "unpaid_basis_points": row.renewal_unpaid_basis_points,
             "verdict": row.renewal_verdict}
            for row in renewal_risk_lines(
                [(str(row["sponsor"]), int(str(row["package_cents"])),
                  min(int(str(row["paid_cents"])),
                      int(str(row["package_cents"]))),
                  str(row["ends_on"])) for row in dated], as_of=as_of)]


def _deferred_summary_row(rows: list[dict[str, object]], as_of: str) -> dict[str, object] | None:
    """Deferred revenue summary; None when no dated package exists."""
    from seasonline.sponsor_recognition import deferred_summary

    dated = [row for row in rows if row["package_cents"]
             and row["starts_on"] and row["ends_on"]]
    if not dated:
        return None
    summary = deferred_summary([(str(row["sponsor"]), int(str(row["package_cents"])),
          str(row["starts_on"]), str(row["ends_on"])) for row in dated], as_of=as_of)
    return {"sponsors": summary.deferred_sponsors, "package_cents": summary.deferred_package_cents,
            "recognised_cents": summary.deferred_recognised_cents,
            "deferred_cents": summary.deferred_deferred_cents, "recognised_basis_points":
                summary.deferred_recognised_basis_points,
            "next_month_cents": summary.deferred_next_month_cents,
            "verdict": summary.deferred_verdict}


def _cash_forecast_rows(rows: list[dict[str, object]], as_of: str) -> list[dict[str, object]]:
    """Expected sponsor cash by month; undated sponsors excluded.

    Four instalments over the package window is the board's
    stated assumption, named here rather than hidden in the
    forecast engine; overpaid sponsors cap at the package so
    the forecast never expects negative cash.
    """
    from seasonline.sponsor_recognition import sponsor_cash_forecast

    dated = [row for row in rows if row["package_cents"]
             and row["starts_on"] and row["ends_on"]]
    if not dated:
        return []
    return [{"month_start": row.forecast_month_start.isoformat(),
             "due_cents": row.forecast_due_cents, "overdue_cents": row.forecast_overdue_cents,
             "cumulative_cents": row.forecast_cumulative_cents,
             "sponsors": list(row.forecast_sponsors)}
            for row in sponsor_cash_forecast([(str(row["sponsor"]), int(str(row["package_cents"])),
                  min(int(str(row["paid_cents"])), int(str(row["package_cents"]))),
                  str(row["starts_on"]), str(row["ends_on"]), 4)
                 for row in dated], as_of=as_of)]


def sponsor_exceptions_board(repo: Repository, *, as_of: str,
                             stale_days: int = 30) -> dict[str, object]:
    """Reconciliation exceptions across every live sponsor."""
    from seasonline.sponsor_recognition import (
        exception_kind_lines,
        reconciliation_exceptions,
    )

    exceptions_day = parse_date(as_of, field="as_of").isoformat()
    exceptions_rows = _sponsor_money_rows(repo)
    if not exceptions_rows:
        raise RefusalError("exceptions_board_empty", "no active or expired sponsors to report")
    exceptions = reconciliation_exceptions([(str(row["sponsor"]), int(str(row["package_cents"])),
          int(str(row["invoiced_cents"])), int(str(row["paid_cents"])),
          str(row["starts_on"]), str(row["ends_on"]))
         for row in exceptions_rows], as_of=exceptions_day, stale_days=stale_days)
    return {"as_of": exceptions_day, "stale_days": stale_days, "exception_count": len(exceptions),
            "exception_cents": sum(row.exception_amount_cents
                                   for row in exceptions),
            "exceptions": [{"sponsor": row.exception_sponsor, "kind": row.exception_kind,
                            "amount_cents": row.exception_amount_cents,
                            "detail": row.exception_detail}
                           for row in exceptions],
            "kinds": [{"kind": row.kind_name, "count": row.kind_count,
                       "amount_cents": row.kind_amount_cents,
                       "share_basis_points": row.kind_share_basis_points,
                       "sponsors": list(row.kind_sponsors)}
                      for row in exception_kind_lines(exceptions)]
            if exceptions else []}


def _concentration_row(ageing_lines: tuple[AgeingLine, ...]) -> dict[str, object]:
    """Ageing concentration as a plain board row."""
    from seasonline.sponsor_recognition import ageing_concentration

    concentration = ageing_concentration(ageing_lines)
    return {"fee_types": concentration.concentration_fee_types,
            "total_cents": concentration.concentration_total_cents,
            "worst_fee_type": concentration.concentration_worst_fee_type,
            "worst_cents": concentration.concentration_worst_cents, "worst_basis_points":
                concentration.concentration_worst_basis_points,
            "overdue_cents": concentration.concentration_overdue_cents,
            "verdict": concentration.concentration_verdict}


def fees_ageing_by_type(repo: Repository, *, as_of: str) -> dict[str, object]:
    """Open-balance arrears ageing split by fee type.

    Fee type is the sponsor link first, then the fee schedule's
    ``applies_to``, then the billed party kind, so sponsor,
    team, player and official arrears age on separate lines.
    Only issued, part-paid and overdue invoices with a positive
    stored balance count; drafts and settled invoices are not
    arrears.
    """
    from seasonline.sponsor_recognition import (
        OpenBalance,
        PartyBalance,
        arrears_ageing_by_fee_type,
        arrears_ageing_by_party,
    )

    ageing_day = parse_date(as_of, field="as_of").isoformat()
    ageing_rows = repo.store.query("SELECT i.due_on, i.balance_cents,"
        " COALESCE(sp.name, t.name, p.full_name, 'Unassigned') AS party,"
        " CASE WHEN i.sponsor_id IS NOT NULL THEN 'sponsor'"
        " WHEN fs.applies_to IS NOT NULL THEN fs.applies_to || '_fee'"
        " WHEN i.team_id IS NOT NULL THEN 'team_fee'"
        " WHEN i.player_id IS NOT NULL THEN 'player_fee'"
        " ELSE 'other' END AS fee_type"
        " FROM invoices i"
        " LEFT JOIN fee_schedules fs ON fs.id = i.fee_schedule_id"
        " LEFT JOIN sponsors sp ON sp.id = i.sponsor_id"
        " LEFT JOIN teams t ON t.id = i.team_id"
        " LEFT JOIN players p ON p.id = i.player_id"
        " WHERE i.status IN ('issued', 'part-paid', 'overdue')"
        " AND i.balance_cents > 0 ORDER BY i.due_on, i.id", ())
    if not ageing_rows:
        raise RefusalError("ageing_by_type_empty", "no open invoice balances to age")
    ageing_lines = arrears_ageing_by_fee_type([OpenBalance(balance_fee_type=str(row["fee_type"]),
                     balance_due_on=parse_date(str(row["due_on"]), field="due_on"),
                     balance_cents=int(row["balance_cents"]))
         for row in ageing_rows], as_of=ageing_day)
    return {"as_of": ageing_day, "total_cents": sum(row.ageing_total_cents
                               for row in ageing_lines),
            "fee_types": [{"fee_type": row.ageing_fee_type, "invoices": row.ageing_invoices,
                           "current_cents": row.ageing_current_cents,
                           "days_1_30_cents": row.ageing_1_30_cents,
                           "days_31_60_cents": row.ageing_31_60_cents,
                           "days_61_90_cents": row.ageing_61_90_cents,
                           "over_90_cents": row.ageing_over_90_cents,
                           "total_cents": row.ageing_total_cents, "overdue_basis_points":
                               row.ageing_overdue_basis_points, "verdict": row.ageing_verdict}
                          for row in ageing_lines],
            "concentration": _concentration_row(ageing_lines),
            "parties": [{"party": row.partyageing_name, "invoices": row.partyageing_invoices,
                         "fee_types": list(row.partyageing_fee_types),
                         "current_cents": row.partyageing_current_cents,
                         "overdue_cents": row.partyageing_overdue_cents,
                         "oldest_days": row.partyageing_oldest_days,
                         "total_cents": row.partyageing_total_cents,
                         "verdict": row.partyageing_verdict}
                        for row in arrears_ageing_by_party([PartyBalance(
                                party_name=str(row["party"]), party_fee_type=str(row["fee_type"]),
                                party_due_on=parse_date(str(row["due_on"]), field="due_on"),
                                party_cents=int(row["balance_cents"]))
                             for row in ageing_rows], as_of=ageing_day)]}
