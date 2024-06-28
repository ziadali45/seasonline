"""Live planning adapters beyond the CLI verbs.

``engine_adapters`` backs the four planning verbs; this module binds
the remaining pure engines to stored rows for library callers.  The
rule throughout: facts the store does not hold are parameters, never
invented defaults -- travel distance to a venue is supplied per
official, and an official with no supplied distance is refused by
name rather than scored as living next door.
"""

from __future__ import annotations

from seasonline.fees_allocation import arrears_ageing
from seasonline.matchday_planning import ExpiryItem, expiry_forecast
from seasonline.recommendation_adapters import official_recommendations
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    ClauseBuilder,
)
from seasonline.timeutil import as_of_date, parse_date

__all__ = ["official_recommendations"]

_AGEING_LABELS = ("current", "days_1_30", "days_31_60", "days_61_90",
                  "over_90")


def arrears_ageing_report(repo: Repository, *, as_of: str,
                          team_id: int | None = None,
                          season_id: int | None = None) -> dict[str, object]:
    """Age every open invoice balance into the published buckets.

    Open means issued, part-paid or overdue with a positive balance;
    draft, paid, void and written-off invoices never enter arrears,
    and a negative stored balance refuses in the engine instead of
    netting against other teams.  Team/season filters are checked for
    existence so a typo is a refusal, not an empty report.
    """
    ageing_assessed_on = as_of_date(as_of)
    ageing_filter = ClauseBuilder(
        "status IN ('issued', 'part-paid', 'overdue')", "balance_cents > 0")
    repo.require_optional("team", team_id)
    ageing_filter.add_if(team_id is not None, "team_id = ?", team_id)
    if season_id is not None:
        _arrears_season = repo.get("season", season_id)
    ageing_filter.add_if(season_id is not None, "season_id = ?", season_id)
    arrears_rows = repo.store.query(
        "SELECT id, due_on, balance_cents FROM invoices"
        + ageing_filter.where_sql + " ORDER BY due_on, id", ageing_filter.bound)
    ageing = arrears_ageing(
        [(str(row["id"]), parse_date(str(row["due_on"]), field="due_on"),
          int(row["balance_cents"])) for row in arrears_rows], as_of=ageing_assessed_on)
    amounts = (ageing.current_cents, ageing.days_1_30_cents,
               ageing.days_31_60_cents, ageing.days_61_90_cents,
               ageing.over_90_cents)
    return {"as_of": as_of, "team_id": team_id, "season_id": season_id,
            "invoice_count": len(arrears_rows),
            "oldest_due_on": arrears_rows[0]["due_on"] if arrears_rows else None,
            "total_cents": ageing.total_cents,
            "buckets": [{"label": label, "cents": cents, "count": count}
                        for label, cents, count in zip(
                            _AGEING_LABELS, amounts, ageing.bucket_counts,
                            strict=True)]}


def expiry_report(repo: Repository, *, as_of: str,
                  horizons: tuple[int, ...] = (7, 30, 90)) -> dict[str, object]:
    """Forecast document and medical-clearance expiries by horizon band.

    Only live records enter: documents valid/expiring with an expiry
    date, clearances still valid.  Superseded, revoked and already
    status-expired rows are excluded, while a live row whose date has
    passed lands in the expired band where the drift is visible.  The
    engine buckets bare ids, so each kind is forecast separately and
    merged by band -- a document and a clearance sharing an id stay
    distinct items.
    """
    expiry_assessed_on = as_of_date(as_of)
    sources = (
        ("document", "SELECT id, expires_on FROM documents"
                     " WHERE status IN ('valid', 'expiring')"
                     " AND expires_on IS NOT NULL ORDER BY expires_on, id"),
        ("clearance", "SELECT id, expires_on FROM medical_clearances"
                      " WHERE status = 'valid'"
                      " ORDER BY expires_on, id"))
    details: dict[tuple[str, int], str] = {}
    merged: dict[str, tuple[int | None, list[dict[str, object]]]] = {}
    expiry_sequence: list[str] = []
    for kind, sql in sources:
        expiry_items: list[ExpiryItem] = []
        for row in repo.store.query(sql):
            details[(kind, int(row["id"]))] = str(row["expires_on"])
            expiry_items.append(ExpiryItem(int(row["id"]), kind, parse_date(
                str(row["expires_on"]), field="expires_on")))
        for bucket in expiry_forecast(tuple(expiry_items), expiry_assessed_on,
                                      horizons):
            entry = merged.get(bucket.label)
            if entry is None:
                entry = (bucket.horizon_days, [])
                merged[bucket.label] = entry
                expiry_sequence.append(bucket.label)
            for subject_id in bucket.subject_ids:
                expires_on = details[(kind, subject_id)]
                entry[1].append({
                    "kind": kind, "id": subject_id,
                    "expires_on": expires_on,
                    "days_until": (parse_date(expires_on,
                                              field="expires_on")
                                   - expiry_assessed_on).days})
    buckets: list[dict[str, object]] = []
    for label in expiry_sequence:
        horizon_days, bucket_items = merged[label]
        bucket_items.sort(key=lambda item: (str(item["expires_on"]),
                                            str(item["kind"]),
                                            str(item["id"]).zfill(12)))
        buckets.append({"label": label, "horizon_days": horizon_days,
                        "items": bucket_items,
                        "count": len(bucket_items)})
    return {"as_of": as_of, "horizons": list(horizons),
            "total": len(details), "buckets": buckets}
