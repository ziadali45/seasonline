"""Live club risk, evidence and audit summary boards.

Reads the same club facts as the licence checklist; the
audit summary composes all four boards over one facts read,
so its lines can never judge different snapshots.
"""

from __future__ import annotations

from seasonline.club_audit_summary import audit_lines, audit_summary
from seasonline.club_licensing import licence_lines
from seasonline.club_licensing_adapters import club_facts
from seasonline.club_licensing_boards import evidence_lines, renewal_lines, risk_lines
from seasonline.repository import Repository
from seasonline.timeutil import parse_date


def season_club_risk(repo: Repository, season_id: int, *, as_of: str,
                     high_score: int = 50, medium_score: int = 20) -> dict[str, object]:
    """Composite club risk rating per club at ``as_of``."""
    risk_facts = club_facts(repo, season_id, as_of=as_of)
    risk_board = risk_lines(risk_facts, high_score=high_score, medium_score=medium_score)
    return {"season_id": season_id, "as_of": as_of, "clubs": len(risk_board),
            "high": sum(1 for row in risk_board if row.risk_verdict == "high"),
            "lines": [{"team_id": row.risk_team_id, "club": row.risk_club,
                       "score": row.risk_score, "overdue_cents": row.risk_overdue_cents,
                       "oldest_overdue_days": row.risk_oldest_overdue_days,
                       "open_cases": row.risk_open_cases,
                       "points_deducted": row.risk_points_deducted,
                       "fines_cents": row.risk_fines_cents,
                       "ineligible_cases": row.risk_ineligible_cases,
                       "pending_registrations": row.risk_pending_registrations,
                       "verdict": row.risk_verdict, "reasons": list(row.risk_reasons)}
                      for row in risk_board]}


def season_club_evidence(repo: Repository, season_id: int, *,
                         as_of: str) -> dict[str, object]:  # evidence board
    """Audit evidence completeness per club at ``as_of``."""
    evidence_facts = club_facts(repo, season_id, as_of=as_of)
    evidence_day = parse_date(as_of, field="as_of")  # evidence reading day
    evidence_board = evidence_lines(evidence_facts, as_of=evidence_day)
    return {"season_id": season_id, "as_of": as_of, "clubs": len(evidence_board),
            "complete": sum(1 for row in evidence_board
                            if row.evidence_verdict == "complete"),
            "lines": [{"team_id": row.evidence_team_id, "club": row.evidence_club,
                       "present": row.evidence_present, "required": row.evidence_required,
                       "complete_bp": row.evidence_complete_bp,
                       "states": [[kind, state] for kind, state in row.evidence_states],
                       "verdict": row.evidence_verdict, "gaps": list(row.evidence_gaps)}
                      for row in evidence_board]}


def season_club_audit(repo: Repository, season_id: int, *, as_of: str,
                      changing_rooms: int = 2) -> dict[str, object]:  # audit
    """Club audit summary verdict per club at ``as_of``."""
    audit_facts = club_facts(repo, season_id, as_of=as_of)
    audit_day = parse_date(as_of, field="as_of")
    audit_composed = audit_lines(
        licence_lines(audit_facts, as_of=audit_day, changing_rooms=changing_rooms),
        renewal_lines(audit_facts, as_of=audit_day), risk_lines(audit_facts),
        evidence_lines(audit_facts, as_of=audit_day))
    audit_rollup = audit_summary(audit_composed)
    return {"season_id": season_id, "as_of": as_of, "clubs": audit_rollup.audit_clubs,
            "pass": audit_rollup.audit_pass, "conditional": audit_rollup.audit_conditional,
            "fail": audit_rollup.audit_fail,
            "lines": [{"team_id": row.audit_team_id, "club": row.audit_club,
                       "licence": row.audit_licence,
                       "licence_score_bp": row.audit_licence_score_bp,
                       "renewal": row.audit_renewal, "risk": row.audit_risk,
                       "risk_score": row.audit_risk_score,
                       "evidence_bp": row.audit_evidence_bp, "verdict": row.audit_verdict,
                       "ok": row.ok, "blockers": list(row.blockers)}
                      for row in audit_composed]}
