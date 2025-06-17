"""Club audit summary: one verdict per club across every board.

Composes licence checklist, renewal readiness, risk rating
and evidence completeness into the audit line a licensing
officer reads first.  Composition only: blockers keep the
stable codes their own boards minted, prefixed by the board
that owns them, so an audit line traces back to its board.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass as _audit_dataclass
from typing import NamedTuple

from seasonline.board_shapes import verdict_count
from seasonline.club_licensing import LicenceLine
from seasonline.club_licensing_boards import EvidenceLine, RenewalLine, RiskLine
from seasonline.errors import refuse_input_if as _audit_bad
from seasonline.verdicts import BlockerVerdict


@_audit_dataclass(frozen=True, slots=True, kw_only=True)
class AuditLine(BlockerVerdict):
    """One club's audit verdict across licence, risk, evidence."""

    audit_team_id: int
    audit_club: str
    audit_licence: str
    audit_licence_score_bp: int
    audit_renewal: str
    audit_risk: str
    audit_risk_score: int
    audit_evidence_bp: int
    audit_verdict: str


def audit_lines(licences: Sequence[LicenceLine], renewals: Sequence[RenewalLine],
                risks: Sequence[RiskLine],
                evidence: Sequence[EvidenceLine]) -> tuple[AuditLine, ...]:
    """Compose board lines into pass, conditional or fail audits.

    The four boards must judge the same clubs; a club one
    board never judged refuses rather than composing around
    the gap.  ``fail`` is a refused licence, an overdue
    renewal, high risk or missing evidence; ``pass`` needs a
    licensed club with a ready renewal, low risk and
    complete evidence; anything else is ``conditional``,
    the audit outcome that names its conditions as blockers.
    """
    audit_renewals = {row.renewal_team_id: row for row in renewals}
    audit_risks = {row.risk_team_id: row for row in risks}
    audit_evidence = {row.evidence_team_id: row for row in evidence}
    audit_panel = {row.licence_team_id for row in licences}
    _audit_bad(not audit_panel, "lic_audit_empty", "club audit needs a panel")
    _audit_bad(set(audit_renewals) != audit_panel or set(audit_risks) != audit_panel
               or set(audit_evidence) != audit_panel, "lic_audit_panel_mismatch",
               "licence, renewal, risk and evidence must judge the same clubs")
    audit_found: list[AuditLine] = []
    for licence_row in licences:
        renewal_row = audit_renewals[licence_row.licence_team_id]
        risk_row = audit_risks[licence_row.licence_team_id]
        evidence_row = audit_evidence[licence_row.licence_team_id]
        audit_blockers = tuple(
            [f"licence:{blocker}" for blocker in licence_row.licence_blockers]
            + [f"renewal:{blocker}" for blocker in renewal_row.renewal_blockers]
            + [f"risk:{reason}" for reason in risk_row.risk_reasons]
            + [f"evidence:{gap}" for gap in evidence_row.evidence_gaps])
        audit_failed = (licence_row.licence_verdict == "refused"
                        or renewal_row.renewal_verdict == "overdue"
                        or risk_row.risk_verdict == "high"
                        or evidence_row.evidence_verdict == "missing")
        audit_passed = (licence_row.licence_verdict == "licensed"
                        and renewal_row.renewal_verdict == "ready"
                        and risk_row.risk_verdict == "low"
                        and evidence_row.evidence_verdict == "complete")
        audit_found.append(AuditLine(audit_team_id=licence_row.licence_team_id,
            audit_club=licence_row.licence_club,
            audit_licence=licence_row.licence_verdict,
            audit_licence_score_bp=licence_row.licence_score_bp,
            audit_renewal=renewal_row.renewal_verdict, audit_risk=risk_row.risk_verdict,
            audit_risk_score=risk_row.risk_score,
            audit_evidence_bp=evidence_row.evidence_complete_bp,
            audit_verdict=("fail" if audit_failed
                           else "pass" if audit_passed else "conditional"),
            blockers=audit_blockers))
    audit_rank = {"fail": 0, "conditional": 1, "pass": 2}
    return tuple(sorted(audit_found, key=lambda row: (audit_rank[row.audit_verdict],
                                                      row.audit_club)))


class AuditSummary(NamedTuple):
    """Season audit rollup counts by verdict."""

    audit_clubs: int
    audit_pass: int
    audit_conditional: int
    audit_fail: int


def audit_summary(lines: Sequence[AuditLine]) -> AuditSummary:
    """Count audit verdicts; an empty board refuses."""
    _audit_bad(not lines, "lic_audit_summary_empty", "audit summary needs lines")
    return AuditSummary(audit_clubs=len(lines),
        audit_pass=verdict_count(lines, "audit_verdict", "pass"),
        audit_conditional=verdict_count(lines, "audit_verdict", "conditional"),
        audit_fail=verdict_count(lines, "audit_verdict", "fail"))
