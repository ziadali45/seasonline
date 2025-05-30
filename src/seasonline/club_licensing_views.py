"""Live club risk, evidence and audit summary boards.

Reads the same club facts as the licence checklist; the
audit summary composes all four boards over one facts read,
so its lines can never judge different snapshots.
"""

from __future__ import annotations

from seasonline.board_shapes import board_lines, season_board, verdict_count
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
    return season_board(season_id, as_of, clubs=len(risk_board),
        high=verdict_count(risk_board, "risk_verdict", "high"),
        lines=board_lines(risk_board, ("team_id", "risk_team_id"), ("club", "risk_club"),
            ("score", "risk_score"), ("overdue_cents", "risk_overdue_cents"),
            ("oldest_overdue_days", "risk_oldest_overdue_days"), ("open_cases", "risk_open_cases"),
            ("points_deducted", "risk_points_deducted"), ("fines_cents", "risk_fines_cents"),
            ("ineligible_cases", "risk_ineligible_cases"),
            ("pending_registrations", "risk_pending_registrations"), ("verdict", "risk_verdict"),
            ("reasons", lambda row: list(row.risk_reasons))))


def season_club_evidence(repo: Repository, season_id: int, *,
                         as_of: str) -> dict[str, object]:  # evidence board
    """Audit evidence completeness per club at ``as_of``."""
    evidence_facts = club_facts(repo, season_id, as_of=as_of)
    evidence_day = parse_date(as_of, field="as_of")  # evidence reading day
    evidence_board = evidence_lines(evidence_facts, as_of=evidence_day)
    return season_board(season_id, as_of, clubs=len(evidence_board),
        complete=verdict_count(evidence_board, "evidence_verdict", "complete"),
        lines=board_lines(evidence_board, ("team_id", "evidence_team_id"),
            ("club", "evidence_club"), ("present", "evidence_present"),
            ("required", "evidence_required"), ("complete_bp", "evidence_complete_bp"),
            ("states", lambda row: [[kind, state] for kind, state in row.evidence_states]),
            ("verdict", "evidence_verdict"), ("gaps", lambda row: list(row.evidence_gaps))))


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
    return season_board(season_id, as_of, clubs=audit_rollup.audit_clubs,
        **{"pass": audit_rollup.audit_pass},
        conditional=audit_rollup.audit_conditional, fail=audit_rollup.audit_fail,
        lines=board_lines(audit_composed, ("team_id", "audit_team_id"), ("club", "audit_club"),
            ("licence", "audit_licence"), ("licence_score_bp", "audit_licence_score_bp"),
            ("renewal", "audit_renewal"), ("risk", "audit_risk"),
            ("risk_score", "audit_risk_score"), ("evidence_bp", "audit_evidence_bp"),
            ("verdict", "audit_verdict"), ("ok", "ok"),
            ("blockers", lambda row: list(row.blockers))))
