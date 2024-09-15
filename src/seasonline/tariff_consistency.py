"""Tariff consistency audit: same offence, differing sanctions.

The published tariff prices an offence once; decided cases show
what divisions actually imposed.  This module audits decided
sanctions offence by offence -- spread of fines, bans and points
across divisions, deviation from the tariff in basis points --
so a division quietly fining double its neighbour for the same
offence is a named line, not an anecdote.  Pure functions over
caller-supplied decided-case facts; malformed facts refuse.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.discipline_tariff import _canonical, tariff_for
from seasonline.errors import refuse_input_if as _tariff_bad
from seasonline.money import basis_points_of


class DecidedSanction(NamedTuple):
    """One decided case: offence, division and sanction imposed."""

    decided_case_id: int
    decided_offence: str
    decided_division: str
    decided_fine_cents: int
    decided_matches_banned: int
    decided_points_deducted: int


class OffenceConsistencyLine(NamedTuple):
    """Sanction spread for one offence across every division."""

    consistency_offence: str
    consistency_cases: int
    consistency_divisions: tuple[str, ...]
    consistency_tariff_fine_cents: int
    consistency_min_fine_cents: int
    consistency_max_fine_cents: int
    consistency_mean_fine_cents: int
    consistency_fine_spread_basis_points: int
    consistency_ban_spread: int
    consistency_points_spread: int
    consistency_verdict: str


def _checked_decided(cases: Sequence[DecidedSanction]
                     ) -> tuple[DecidedSanction, ...]:
    """Decided cases validated; unknown offences refuse via tariff."""
    _tariff_bad(not cases, "tariff_cases_empty",
                "at least one decided case is required")
    _tariff_bad(any(case.decided_case_id < 1 for case in cases),
                "tariff_case_id", "decided case id must be positive")
    _tariff_bad(len({case.decided_case_id for case in cases}) != len(cases),
                "tariff_case_duplicate", "decided case ids must be unique")
    _tariff_bad(any(not case.decided_division.strip() for case in cases),
                "tariff_division_blank", "decided division must be named")
    _tariff_bad(any(case.decided_fine_cents < 0 for case in cases),
                "tariff_fine_negative", "decided fine must not be negative")
    _tariff_bad(any(not 0 <= case.decided_matches_banned <= 100
                    for case in cases),
                "tariff_ban_range", "decided ban must lie in 0..100 matches")
    _tariff_bad(any(not 0 <= case.decided_points_deducted <= 30
                    for case in cases),
                "tariff_points_range", "decided points must lie in 0..30")
    for case in cases:
        tariff_for(case.decided_offence)  # unknown offence: typed refusal
    return tuple(cases)


def offence_consistency_lines(cases: Sequence[DecidedSanction], *,
                              spread_tolerance_bp: int = 2500
                              ) -> tuple[OffenceConsistencyLine, ...]:
    """Per-offence sanction spread across divisions, worst first.

    Fine spread is (max - min) as basis points of the tariff
    fine, floored once, so offences with different tariff levels
    compare on one scale.  The verdict is ``inconsistent`` when
    the fine spread beats ``spread_tolerance_bp`` or bans/points
    differ at all across divisions for the same offence -- a ban
    is not a price, so no tolerance band applies to it --
    ``single_division`` when only one division decided the
    offence (nothing to compare), and ``consistent`` otherwise.
    """
    _tariff_bad(not 0 <= spread_tolerance_bp <= 100_000,
                "tariff_spread_tolerance",
                "spread tolerance must lie in 0..100000bp")
    consistency_cases = _checked_decided(cases)
    consistency_lines: list[OffenceConsistencyLine] = []
    for consistency_offence in sorted(
            {_canonical(case.decided_offence)
             for case in consistency_cases}):
        consistency_mine = [case for case in consistency_cases
                            if _canonical(case.decided_offence)
                            == consistency_offence]
        consistency_tariff = tariff_for(consistency_offence)
        consistency_fines = [case.decided_fine_cents
                             for case in consistency_mine]
        consistency_spread_bp = basis_points_of(
            max(consistency_fines) - min(consistency_fines),
            consistency_tariff.fine_cents)
        consistency_ban_spread = (
            max(case.decided_matches_banned for case in consistency_mine)
            - min(case.decided_matches_banned for case in consistency_mine))
        consistency_points_spread = (
            max(case.decided_points_deducted for case in consistency_mine)
            - min(case.decided_points_deducted for case in consistency_mine))
        consistency_divisions = tuple(sorted(
            {case.decided_division for case in consistency_mine}))
        consistency_verdict = (
            "single_division" if len(consistency_divisions) == 1
            else "inconsistent" if consistency_spread_bp > spread_tolerance_bp
            or consistency_ban_spread or consistency_points_spread
            else "consistent")
        consistency_lines.append(OffenceConsistencyLine(
            consistency_offence=consistency_offence,
            consistency_cases=len(consistency_mine),
            consistency_divisions=consistency_divisions,
            consistency_tariff_fine_cents=consistency_tariff.fine_cents,
            consistency_min_fine_cents=min(consistency_fines),
            consistency_max_fine_cents=max(consistency_fines),
            consistency_mean_fine_cents=(sum(consistency_fines)
                                         // len(consistency_fines)),
            consistency_fine_spread_basis_points=consistency_spread_bp,
            consistency_ban_spread=consistency_ban_spread,
            consistency_points_spread=consistency_points_spread,
            consistency_verdict=consistency_verdict))
    consistency_rank = {"inconsistent": 0, "consistent": 1,
                        "single_division": 2}
    return tuple(sorted(consistency_lines, key=lambda row: (
        consistency_rank[row.consistency_verdict],
        -row.consistency_fine_spread_basis_points,
        row.consistency_offence)))
