"""Audit-trail report over the stored hash-chained log."""

from __future__ import annotations

from seasonline import trail_report
from seasonline.repository import Repository
from tests.factories import ACTOR, AT


def test_trail_report_chain_and_summary(
        repo: Repository, setup: dict) -> None:
    report = trail_report.audit_trail_report(repo)
    assert report["total_rows"] == report["row_count"] > 0
    chain = report["chain"]
    assert chain["ok"] is True
    assert chain["gaps"] == []
    assert chain["duplicate_hashes"] == []
    assert chain["verified_ok"] is True
    assert chain["verified_rows"] == report["total_rows"]
    assert chain["head_hash"] == chain["verified_head"]
    assert report["summary"]["by_actor"] == [
        [ACTOR, report["total_rows"]]]
    assert report["summary"]["by_day"] == [
        ["2026-08-01", report["total_rows"]]]
    entities = dict(report["summary"]["by_entity"])
    assert entities["league"] == 1
    assert entities["team"] == 2
    nobody = trail_report.audit_trail_report(repo, actor="nobody")
    assert nobody["row_count"] == 0
    assert nobody["summary"]["by_actor"] == []
    # The chain verdict still covers the whole log.
    assert nobody["chain"]["ok"] is True
    assert nobody["total_rows"] == report["total_rows"]


def test_trail_report_reversal_burst_and_off_hours(
        repo: Repository, setup: dict) -> None:
    notice = repo.create("communication", {
        "audience": "all-teams", "subject": "Pitch change",
        "body": "Moved to pitch two.",
    }, actor=ACTOR, at=AT, status="draft")
    repo.domain_transition("communication", int(notice["id"]), "cancelled",
                    actor=ACTOR, at=AT)
    report = trail_report.audit_trail_report(repo, burst_threshold=2)
    assert report["reversals"] == [{
        "entity": "communication", "entity_id": notice["id"],
        "actor": ACTOR,
        "create_id": report["reversals"][0]["create_id"],
        "reversal_id": report["reversals"][0]["reversal_id"],
        "kind": "cancelled", "elapsed_seconds": 0}]
    assert report["reversals"][0]["reversal_id"] == (
        report["reversals"][0]["create_id"] + 1)
    # Every setup row shares one timestamp: a single burst.
    assert len(report["bursts"]) == 1
    assert report["bursts"][0]["actor"] == ACTOR
    assert len(report["bursts"][0]["audit_ids"]) == report["total_rows"]
    # 2026-08-01 is a Saturday, outside the default working week.
    assert len(report["off_hours"]) == report["total_rows"]
    assert {row["reason"] for row in report["off_hours"]} == {
        "non_workday"}
    saturday = trail_report.audit_trail_report(
        repo, workdays=(0, 1, 2, 3, 4, 5))
    assert saturday["off_hours"] == []
