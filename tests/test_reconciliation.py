"""Derived-total reconciliation against the demo seed and corruption."""

from __future__ import annotations

from seasonline import seed
from seasonline.reconciliation import derived_drift, drift_summary, repair_derived
from seasonline.repository import Repository
from tests.factories import ACTOR, AT


def _drift_map(repo: Repository) -> dict[tuple[str, int, str], dict[str, object]]:
    return {(str(row["entity"]), int(str(row["entity_id"])), str(row["field"])): row
            for row in derived_drift(repo)}


def test_seeded_drift_names_unmaintained_totals(repo: Repository) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    drift = _drift_map(repo)
    assert drift[("venue", 1, "fixtures_hosted")]["computed"] == 2
    assert drift[("season", 1, "fixtures_total")]["computed"] == 6
    assert drift[("season", 1, "fixtures_played")]["computed"] == 2
    assert drift[("division", 1, "team_count")]["computed"] == 4
    assert drift[("team", 2, "points")]["computed"] == 3
    assert drift[("team", 1, "points")]["computed"] == 1
    assert drift[("player", 7, "active_registrations")]["computed"] == 1
    # Maintained totals do not drift: invoices, fixture scores, squad counts.
    assert not [key for key in drift if key[0] in ("invoice", "fixture")]
    assert ("team", 2, "registered_players") not in drift
    summary = drift_summary(repo)
    assert summary["drift_rows"] == len(drift)
    assert "sponsor.invoiced_cents" in str(summary["unreconciled"])


def test_repair_writes_computed_values_and_audits(repo: Repository) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    before = len(derived_drift(repo))
    result = repair_derived(repo, actor=ACTOR, at=AT)
    assert result["repaired"] == before and result["remaining_drift"] == 0
    assert repo.get("venue", 1)["fixtures_hosted"] == 2
    assert repo.get("season", 1)["fixtures_total"] == 6
    assert repo.get("team", 2)["points"] == 3
    assert repo.get("player", 7)["active_registrations"] == 1
    audit = repo.store.query(
        "SELECT action, actor FROM audit_log WHERE action = 'reconcile'")
    assert len(audit) == 1 and audit[0]["actor"] == ACTOR
    again = repair_derived(repo, actor=ACTOR, at=AT)
    assert again["repaired"] == 0 and again["remaining_drift"] == 0


def test_corrupted_totals_are_detected_with_delta(repo: Repository) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    repair_derived(repo, actor=ACTOR, at=AT)
    repo.set_derived("invoice", 1, {"balance_cents": 49999}, at=AT)
    repo.set_derived("team", 2, {"registered_players": 99}, at=AT)
    repo.set_derived("fixture", 5, {"home_score": 7}, at=AT)
    drift = _drift_map(repo)
    assert drift[("invoice", 1, "balance_cents")]["delta"] == 1
    assert drift[("team", 2, "registered_players")]["computed"] == 6
    stale = drift[("fixture", 5, "home_score")]
    assert stale["stored"] == 7 and stale["computed"] is None
    assert stale["delta"] is None
    repair_derived(repo, actor=ACTOR, at=AT)
    assert derived_drift(repo) == []
    assert repo.get("fixture", 5)["home_score"] is None
