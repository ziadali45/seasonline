"""Academy trial intake funnel by declared source.

Trialists arrive from scouting, schools and open days; the
funnel is judged per source so a high-volume low-conversion
source cannot hide behind scouted quality.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("TrialBoard", "TrialLine", "TrialSource", "trial_board")


class TrialSource(NamedTuple):
    """Declared trial funnel counts for one source."""

    trial_source: str
    trial_trialists: int
    trial_offered: int
    trial_signed: int


class TrialLine(NamedTuple):
    """Conversion verdict for one trial source."""

    trial_line_source: str
    trial_line_offer_rate_bp: int
    trial_line_sign_rate_bp: int
    trial_line_verdict: str


class TrialBoard(NamedTuple):
    """All sources with overall sign rate."""

    trial_lines: tuple[TrialLine, ...]
    trial_overall_sign_bp: int


def trial_board(sources: Sequence[TrialSource], *,
                min_sign_rate_bp: int = 1000) -> TrialBoard:
    """Offer and sign conversion per trial source."""
    refuse_empty(sources, "trial_no_sources",
                 "no trial sources declared")
    lines: list[TrialLine] = []
    trialists_total = signed_total = 0
    for source in sources:
        refuse_negative("trial_count_negative",
                        f"source {source.trial_source!r}",
                        source.trial_trialists, source.trial_offered,
                        source.trial_signed)
        sign_bp = basis_points_of(source.trial_signed,
                                  source.trial_trialists)
        verdict = ("no_trialists" if not source.trial_trialists
                   else "low_conversion" if sign_bp < min_sign_rate_bp
                   else "converting")
        trialists_total += source.trial_trialists
        signed_total += source.trial_signed
        lines.append(TrialLine(
            source.trial_source,
            basis_points_of(source.trial_offered, source.trial_trialists),
            sign_bp, verdict))
    lines.sort(key=lambda line: line.trial_line_sign_rate_bp)
    return TrialBoard(tuple(lines),
                      basis_points_of(signed_total, trialists_total))
