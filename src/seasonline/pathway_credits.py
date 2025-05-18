"""Homegrown pathway credits: trained-at-club years toward a quota.

Pure functions over caller-supplied training histories.  A player
counts homegrown when they spent the required years training at
the club (or in its association) inside the youth window; partial
histories earn partial credit in basis points so a squad one year
short on one player reads differently from a squad with nobody
coming through.  The board judges the quota, never invents years.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.board_shapes import verdict_count
from seasonline.errors import refuse_input_if as _credit_bad
from seasonline.money import basis_points_of


class CreditEntry(NamedTuple):
    """One player's training history inside the youth window."""

    credit_player_id: int
    credit_name: str
    credit_club_years: int
    credit_association_years: int


class CreditLine(NamedTuple):
    """Homegrown verdict for one player, credit in basis points."""

    credit_line_player_id: int
    credit_line_name: str
    credit_line_status: str
    credit_line_credit_bp: int
    credit_line_years_short: int


class CreditBoard(NamedTuple):
    """Squad homegrown position against the quota minimum."""

    credit_lines: tuple[CreditLine, ...]
    credit_club_trained: int
    credit_association_trained: int
    credit_not_homegrown: int
    credit_total_bp: int
    credit_shortfall: int
    credit_verdict: str


def homegrown_credit_board(entries: Sequence[CreditEntry], *,
                           required_years: int = 3,
                           quota_minimum: int = 8) -> CreditBoard:
    """Judge homegrown credits and the quota they must reach.

    Club-trained beats association-trained when both qualify: the
    stronger pathway claim is the one a registration list prints.
    Credit is the better of the two histories as basis points of
    the required years, capped at full credit -- extra years are
    depth, not double credit.  ``credit_shortfall`` counts whole
    homegrown players still needed; the verdict is ``quota_met``
    or ``quota_short`` with that exact number beside it.
    """
    _credit_bad(not entries, "credit_entries_empty",
                "at least one player history is required")
    _credit_bad(not 1 <= required_years <= 8, "credit_required_years",
                "required training years must lie in 1..8")
    _credit_bad(not 0 <= quota_minimum <= 40, "credit_quota_minimum",
                "homegrown quota minimum must lie in 0..40")
    _credit_bad(any(entry.credit_player_id < 1 for entry in entries),
                "credit_player_id", "credit player id must be positive")
    _credit_bad(any(not entry.credit_name.strip() for entry in entries),
                "credit_player_name", "credit player name must be non-blank")
    _credit_bad(any(not 0 <= entry.credit_club_years <= 12
                    or not 0 <= entry.credit_association_years <= 12
                    for entry in entries),
                "credit_years", "training years must lie in 0..12")
    credit_ids = [entry.credit_player_id for entry in entries]
    _credit_bad(len(set(credit_ids)) != len(credit_ids), "credit_player_duplicate",
                "a player history appears once on a credit board")
    lines: list[CreditLine] = []
    for credit_entry in entries:
        best_years = max(credit_entry.credit_club_years,
                         credit_entry.credit_association_years)
        status = "not_homegrown"
        if credit_entry.credit_club_years >= required_years:
            status = "club_trained"
        elif credit_entry.credit_association_years >= required_years:
            status = "association_trained"
        lines.append(CreditLine(
            credit_line_player_id=credit_entry.credit_player_id,
            credit_line_name=credit_entry.credit_name,
            credit_line_status=status,
            credit_line_credit_bp=basis_points_of(
                min(best_years, required_years), required_years),
            credit_line_years_short=max(required_years - best_years, 0)))
    club = verdict_count(lines, "credit_line_status", "club_trained")
    association = sum(1 for line in lines
                      if line.credit_line_status == "association_trained")
    homegrown = club + association
    shortfall = max(quota_minimum - homegrown, 0)
    return CreditBoard(
        credit_lines=tuple(lines), credit_club_trained=club,
        credit_association_trained=association,
        credit_not_homegrown=len(lines) - homegrown,
        credit_total_bp=sum(line.credit_line_credit_bp for line in lines),
        credit_shortfall=shortfall,
        credit_verdict="quota_met" if shortfall == 0 else "quota_short")
