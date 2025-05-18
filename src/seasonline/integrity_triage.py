"""Integrity triage queue: cases and anomaly flags in one order.

No integrity-case entity is stored; the queue composes the
stored discipline cases and incidents with the anomaly flags
the monitoring boards raise, each item carrying its source
kind and stable flag codes so an operator can trace every
queue position back to the board that raised it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _triage_bad

TRIAGE_KINDS = ("discipline_case", "incident", "result_pattern",
                "official_pairing", "discipline_anomaly",
                "movement_pattern", "conflict")
_OPEN_STATUSES = ("reported", "charged", "hearing", "appealed",
                  "investigating", "flagged")


class TriageFact(NamedTuple):
    """One queue candidate from a case, incident or board flag."""

    tri_kind: str
    tri_ref: str
    tri_subject: str
    tri_severity: int
    tri_age_days: int = 0
    tri_status: str = "flagged"
    tri_flags: tuple[str, ...] = ()


class TriageLine(NamedTuple):
    """One queue item with its exact triage score."""

    tri_kind: str
    tri_ref: str
    tri_subject: str
    tri_severity: int
    tri_age_days: int
    tri_status: str
    tri_flags: tuple[str, ...]
    tri_score: int
    tri_verdict: str


def triage_lines(facts: Sequence[TriageFact], *, urgent_score: int = 60,
                 review_score: int = 30) -> tuple[TriageLine, ...]:
    """Triage queue, highest score first, ties by age then ref.

    Score is exact integer arithmetic: ten per severity point,
    one per week open capped at ten, and ten while the item is
    in an open status.  Closed items stay in the queue as
    ``monitor`` rather than vanishing, so a decided case that
    still carries anomaly flags remains visible.
    """
    _triage_bad(not facts, "watch_triage_empty", "at least one triage fact is required")
    _triage_bad(not 1 <= review_score <= urgent_score <= 1000, "watch_triage_scores",
                "triage scores must satisfy 1 <= review <= urgent <= 1000")
    _triage_bad(any(row.tri_kind not in TRIAGE_KINDS for row in facts),
                "watch_triage_kind", "triage kind must be a known source")
    _triage_bad(any(not row.tri_ref.strip() or not row.tri_subject.strip()
                    or not row.tri_status.strip() for row in facts),
                "watch_triage_names", "triage ref, subject and status must be named")
    _triage_bad(len({(row.tri_kind, row.tri_ref) for row in facts}) != len(facts),
                "watch_triage_duplicate", "triage items must be unique per kind and ref")
    _triage_bad(any(not 0 <= row.tri_severity <= 20 or row.tri_age_days < 0
                    for row in facts), "watch_triage_severity",
                "triage severity must lie in 0..20 and age must not be negative")
    found: list[TriageLine] = []
    for row in facts:
        score = row.tri_severity * 10 + min(row.tri_age_days // 7, 10) \
            + (10 if row.tri_status in _OPEN_STATUSES else 0)
        found.append(TriageLine(tri_kind=row.tri_kind, tri_ref=row.tri_ref,
            tri_subject=row.tri_subject, tri_severity=row.tri_severity,
            tri_age_days=row.tri_age_days, tri_status=row.tri_status,
            tri_flags=row.tri_flags, tri_score=score,
            tri_verdict=("urgent" if score >= urgent_score else
                         "review" if score >= review_score else "monitor")))
    return tuple(sorted(found, key=lambda row: (-row.tri_score, -row.tri_age_days,
                                                row.tri_kind, row.tri_ref)))
