"""Derived-total reconciliation: stored totals versus recomputed truth.

Some derived columns are maintained by their domain verb on every write
(invoice totals, payment allocation); others are snapshots nobody refreshes
(season fixture counts, venue fixtures hosted, player career totals).
This module recomputes every derived total that has a definable source,
reports drift row by row, and can repair it in one audited transaction.
Derived fields with no source of truth (official assessments and
communication recipients are snapshots taken at decision/send time)
are deliberately excluded and listed in ``UNRECONCILED`` so the
exclusion is explicit, not forgotten.  Sponsor invoiced totals do
have a source since invoices link to sponsors, and are reconciled.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    FIXTURE_DIVISION_JOIN,
    FIXTURE_LIVE_RESULT_JOIN,
    FIXTURES_WITH_DIVISION,
)

UNRECONCILED = (
    "official.assessments (assessment snapshots, no source rows)",
    "communication.recipients (audience snapshot at send time)",
    "suspension.matches_served (served by played fixtures of the "
    "player's team; refreshed by suspension refresh)",
    "credit-note.applied_cents (application is capped by the balance "
    "at apply time, not derivable afterwards)",
)


class DerivedRule(NamedTuple):
    entity: str
    table: str
    field: str
    computed: str  # SQL expression over the row aliased ``x``


def _rule(entity: str, table: str, field: str, computed: str) -> DerivedRule:
    return DerivedRule(entity=entity, table=table, field=field,
                       computed=computed)


RULES: tuple[DerivedRule, ...] = (
    _rule("team", "teams", "registered_players",
          "(SELECT COUNT(*) FROM registrations r WHERE r.team_id = x.id"
          " AND r.status = 'approved')"),
    _rule("team", "teams", "points",
          "(SELECT COALESCE(SUM(CASE"
          " WHEN (f.home_team_id = x.id AND r.home_score > r.away_score)"
          "   OR (f.away_team_id = x.id AND r.away_score > r.home_score)"
          "  THEN s.points_win"
          " WHEN r.home_score = r.away_score THEN s.points_draw"
          " ELSE s.points_loss END), 0)"
          + FIXTURES_WITH_DIVISION +
          " JOIN seasons s ON s.id = d.season_id" + FIXTURE_LIVE_RESULT_JOIN +
          " WHERE x.id IN (f.home_team_id, f.away_team_id))"
          " - (SELECT COALESCE(SUM(points_deducted), 0)"
          "    FROM discipline_cases c WHERE c.team_id = x.id"
          "      AND c.status = 'decided')"),
    _rule("division", "divisions", "team_count",
          "(SELECT COUNT(*) FROM teams t WHERE t.division_id = x.id"
          " AND t.status = 'active')"),
    _rule("season", "seasons", "fixtures_total",
          "(SELECT COUNT(*) FROM fixtures f" + FIXTURE_DIVISION_JOIN +
          " WHERE d.season_id = x.id)"),
    _rule("season", "seasons", "fixtures_played",
          "(SELECT COUNT(*) FROM fixtures f" + FIXTURE_DIVISION_JOIN +
          " WHERE d.season_id = x.id AND f.status = 'played')"),
    _rule("venue", "venues", "fixtures_hosted",
          "(SELECT COUNT(*) FROM fixtures f WHERE f.venue_id = x.id"
          " AND f.status IN ('played', 'forfeited'))"),
    _rule("player", "players", "active_registrations",
          "(SELECT COUNT(*) FROM registrations r WHERE r.player_id = x.id"
          " AND r.status = 'approved')"),
    _rule("player", "players", "career_goals",
          "(SELECT COUNT(*) FROM match_events e WHERE e.player_id = x.id"
          " AND e.event_type IN ('goal', 'penalty') AND e.status != 'void')"),
    _rule("player", "players", "career_cards",
          "(SELECT COUNT(*) FROM match_events e WHERE e.player_id = x.id"
          " AND e.event_type IN ('yellow-card', 'red-card')"
          " AND e.status != 'void')"),
    _rule("official", "officials", "fixtures_officiated",
          "(SELECT COUNT(*) FROM official_assignments a"
          " WHERE a.official_id = x.id AND a.status = 'completed')"),
    _rule("playoff-bracket", "playoff_brackets", "slots_total", "x.seeds - 1"),
    _rule("playoff-bracket", "playoff_brackets", "slots_filled",
          "(SELECT COUNT(*) FROM bracket_slots b WHERE b.bracket_id = x.id"
          " AND b.home_team_id IS NOT NULL AND b.away_team_id IS NOT NULL"
          " AND b.round_name = (SELECT round_name FROM bracket_slots"
          "   WHERE bracket_id = x.id ORDER BY id LIMIT 1))"),
    _rule("invoice", "invoices", "total_cents",
          "(SELECT COALESCE(SUM(amount_cents), 0) FROM invoice_lines l"
          " WHERE l.invoice_id = x.id AND l.status = 'active')"),
    _rule("invoice", "invoices", "paid_cents",
          "(SELECT COALESCE(SUM(amount_cents), 0) FROM allocations a"
          " WHERE a.invoice_id = x.id AND a.status = 'active')"),
    _rule("invoice", "invoices", "credited_cents",
          "(SELECT COALESCE(SUM(applied_cents), 0) FROM credit_notes n"
          " WHERE n.invoice_id = x.id AND n.status = 'applied')"),
    _rule("invoice", "invoices", "balance_cents",
          "(SELECT COALESCE(SUM(amount_cents), 0) FROM invoice_lines l"
          " WHERE l.invoice_id = x.id AND l.status = 'active')"
          " - (SELECT COALESCE(SUM(amount_cents), 0) FROM allocations a"
          "    WHERE a.invoice_id = x.id AND a.status = 'active')"
          " - (SELECT COALESCE(SUM(applied_cents), 0) FROM credit_notes n"
          "    WHERE n.invoice_id = x.id AND n.status = 'applied')"),
    _rule("sponsor", "sponsors", "invoiced_cents",
          "(SELECT COALESCE(SUM(total_cents), 0) FROM invoices i"
          " WHERE i.sponsor_id = x.id"
          " AND i.status NOT IN ('draft', 'void'))"),
    _rule("invoice-line", "invoice_lines", "amount_cents",
          "x.quantity * x.unit_cents"),
    _rule("payment", "payments", "allocated_cents",
          "(SELECT COALESCE(SUM(amount_cents), 0) FROM allocations a"
          " WHERE a.payment_id = x.id AND a.status = 'active')"),
    _rule("payment", "payments", "unallocated_cents",
          "x.amount_cents - (SELECT COALESCE(SUM(amount_cents), 0)"
          " FROM allocations a WHERE a.payment_id = x.id"
          " AND a.status = 'active')"),
    _rule("fixture", "fixtures", "home_score",
          "(SELECT r.home_score FROM results r WHERE r.fixture_id = x.id"
          " AND r.status != 'void' ORDER BY r.id DESC LIMIT 1)"),
    _rule("fixture", "fixtures", "away_score",
          "(SELECT r.away_score FROM results r WHERE r.fixture_id = x.id"
          " AND r.status != 'void' ORDER BY r.id DESC LIMIT 1)"),
)


def derived_drift(repo: Repository) -> list[dict[str, object]]:
    """Every derived total disagreeing with its recomputed value.

    Fixture scores are nullable: a fixture with no live result must carry
    NULL scores, and drift includes a stale score left by a voided result.
    """
    parts = []
    for rule in RULES:
        parts.append((
            f"SELECT '{rule.entity}' AS entity, x.id AS entity_id,"
            f" '{rule.field}' AS field, x.{rule.field} AS stored,"
            f" {rule.computed} AS computed FROM {rule.table} x"
            f" WHERE x.{rule.field} IS NOT {rule.computed}", ()))
    derived_rows = repo.store.union_rows(parts)
    drift: list[dict[str, object]] = []
    for drift_row in derived_rows:
        stored, computed = drift_row["stored"], drift_row["computed"]
        drift.append({
            "entity": drift_row["entity"], "entity_id": drift_row["entity_id"],
            "field": drift_row["field"], "stored": stored, "computed": computed,
            "delta": (int(computed) - int(stored))
            if stored is not None and computed is not None else None,})
    drift.sort(key=lambda item: (str(item["entity"]), int(str(item["entity_id"])),
                                 str(item["field"])))
    return drift


def drift_summary(repo: Repository) -> dict[str, object]:
    drift_rows = derived_drift(repo)
    by_entity: dict[str, int] = {}
    for summary_row in drift_rows:
        by_entity[str(summary_row["entity"])] = by_entity.get(str(summary_row["entity"]), 0) + 1
    return {"drift_rows": len(drift_rows), "by_entity": by_entity,
            "unreconciled": list(UNRECONCILED), "rows": drift_rows}


@atomic("repair_derived")
def repair_derived(repo: Repository, *, actor: str, at: str) -> dict[str, object]:
    """Write every recomputed derived total, audited as one action.

    Repair is explicit and operator-invoked: drift is reported by
    ``derived_drift`` first, and this writes exactly those repaired_rows, grouped
    per entity row, inside one transaction with a single audit entry
    naming the fields touched per entity.
    """
    repaired_rows = derived_drift(repo)
    grouped: dict[tuple[str, int], dict[str, object]] = {}
    for repair_row in repaired_rows:
        key = (str(repair_row["entity"]), int(str(repair_row["entity_id"])))
        grouped.setdefault(key, {})[str(repair_row["field"])] = repair_row["computed"]
    for (entity, entity_id), repair_values in sorted(grouped.items()):
        repo.set_derived(entity, entity_id, repair_values, at=at)
    if repaired_rows:
        repo.store.audit(
            actor=actor, action="reconcile", entity="derived",
            entity_id=None, at=at,
            detail={"repaired": len(repaired_rows),
                    "entities": sorted({entity for entity, _ in grouped})})
    remaining = derived_drift(repo)
    return {"repaired": len(repaired_rows), "remaining_drift": len(remaining),
            "entities_touched": len(grouped)}
