"""Consent coverage for player records by declared purpose.

Player records are processed for declared purposes (registration,
photography, medical sharing, marketing); each purpose needs
its own recorded consent, so coverage is judged per purpose
and a player counted for one purpose never covers another.
Missing consent is named in heads per purpose.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("ConsentBoard", "ConsentLine", "ConsentPurpose",
           "consent_board")


class ConsentPurpose(NamedTuple):
    """Declared consent counts for one processing purpose."""

    consent_purpose: str
    consent_players: int
    consent_recorded: int
    consent_required: bool


class ConsentLine(NamedTuple):
    """Coverage verdict for one processing purpose."""

    consent_line_purpose: str
    consent_line_coverage_bp: int
    consent_line_missing: int
    consent_line_verdict: str


class ConsentBoard(NamedTuple):
    """All purposes with required-purpose gaps counted."""

    consent_lines: tuple[ConsentLine, ...]
    consent_required_gaps: int
    consent_players_missing: int


def consent_board(purposes: Sequence[ConsentPurpose]) -> ConsentBoard:
    """Recorded consent against players, per purpose."""
    refuse_empty(purposes, "consent_no_purposes",
                 "no processing purposes declared")
    lines: list[ConsentLine] = []
    gaps = missing_total = 0
    for purpose in purposes:
        refuse_negative("consent_count_negative",
                        f"purpose {purpose.consent_purpose!r}",
                        purpose.consent_players,
                        purpose.consent_recorded)
        missing = purpose.consent_players - purpose.consent_recorded
        verdict = ("over_recorded" if missing < 0
                   else "complete" if not missing
                   else "required_gap" if purpose.consent_required
                   else "optional_gap")
        gaps += verdict == "required_gap"
        missing_total += max(0, missing)
        lines.append(ConsentLine(
            purpose.consent_purpose,
            basis_points_of(purpose.consent_recorded,
                            purpose.consent_players),
            missing, verdict))
    lines.sort(key=lambda line: line.consent_line_coverage_bp)
    return ConsentBoard(tuple(lines), gaps, missing_total)
