"""Coach-to-player ratios across pathway age bands.

Younger bands need tighter ratios and a qualified lead coach;
both are declared per band.  The board counts players per
coach exactly (basis points, never rounded headcounts) and
names bands that are short of coaches or of qualified leads.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _ratio_bad
from seasonline.money import basis_points_of

__all__ = ("BandStaffing", "RatioBoard", "RatioLine", "ratio_board")


class BandStaffing(NamedTuple):
    """Declared staffing of one pathway band."""

    staff_band: str
    staff_players: int
    staff_coaches: int
    staff_qualified_leads: int
    staff_max_players_per_coach: int
    staff_min_qualified_leads: int


class RatioLine(NamedTuple):
    """One band judged against its ratio and lead floor."""

    line_band: str
    line_players: int
    line_coaches: int
    line_players_per_coach_bp: int
    line_coaches_short: int
    line_leads_short: int
    line_verdict: str


class RatioBoard(NamedTuple):
    """All bands with the count needing staff action."""

    board_lines: tuple[RatioLine, ...]
    board_bands: int
    board_action_needed: int


def _coaches_needed(players: int, max_per_coach: int) -> int:
    return -(-players // max_per_coach) if players else 0


def ratio_board(bands: Sequence[BandStaffing]) -> RatioBoard:
    """Ratio and qualified-lead verdict per declared band."""
    _ratio_bad(not bands, "ratio_no_bands", "no pathway bands declared")
    lines: list[RatioLine] = []
    action = 0
    for band in bands:
        _ratio_bad(min(band.staff_players, band.staff_coaches,
                       band.staff_qualified_leads) < 0,
                   "ratio_count_negative",
                   f"band {band.staff_band!r} carries a negative count")
        _ratio_bad(band.staff_max_players_per_coach <= 0,
                   "ratio_cap_not_positive",
                   f"band {band.staff_band!r} ratio cap must be positive")
        needed = _coaches_needed(band.staff_players,
                                 band.staff_max_players_per_coach)
        coaches_short = max(0, needed - band.staff_coaches)
        leads_short = max(0, band.staff_min_qualified_leads
                          - band.staff_qualified_leads)
        if band.staff_players and not band.staff_coaches:
            verdict = "uncoached"
        elif coaches_short and leads_short:
            verdict = "short_coaches_and_leads"
        elif coaches_short:
            verdict = "short_coaches"
        elif leads_short:
            verdict = "short_qualified_leads"
        else:
            verdict = "staffed"
        action += verdict != "staffed"
        lines.append(RatioLine(
            band.staff_band, band.staff_players, band.staff_coaches,
            basis_points_of(band.staff_players, band.staff_coaches * 100)
            if band.staff_coaches else 0,
            coaches_short, leads_short, verdict))
    lines.sort(key=lambda line: (-line.line_coaches_short, line.line_band))
    return RatioBoard(tuple(lines), len(bands), action)
