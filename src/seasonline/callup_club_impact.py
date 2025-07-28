"""Club impact when internationals are called up together.

One call-up is absorbable; five from one club in one window
can void a fixture programme.  Declared call-ups per club are
judged against the club's registered squad and a declared
share cap, with the exact players-remaining count stated.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _impact_bad
from seasonline.money import basis_points_of

__all__ = ("ClubImpact", "ImpactBoard", "ImpactLine", "impact_board")


class ClubImpact(NamedTuple):
    """One club's declared call-ups in one window."""

    impact_club: str
    impact_squad: int
    impact_called_up: int
    impact_goalkeepers_called: int
    impact_goalkeepers_squad: int


class ImpactLine(NamedTuple):
    """One club's remaining-strength verdict."""

    impact_line_club: str
    impact_line_remaining: int
    impact_line_share_bp: int
    impact_line_verdict: str


class ImpactBoard(NamedTuple):
    """All clubs with the count over the share cap."""

    impact_lines: tuple[ImpactLine, ...]
    impact_over_cap: int
    impact_total_called: int


def impact_board(clubs: Sequence[ClubImpact], *,
                 share_cap_bp: int = 3000) -> ImpactBoard:
    """Called-up share per club against the declared cap."""
    refuse_empty(clubs, "impact_no_clubs", "no clubs supplied")
    _impact_bad(not 0 < share_cap_bp <= 10000, "impact_cap_out_of_range",
                "call-up share cap must lie in 1..10000 basis points")
    lines: list[ImpactLine] = []
    over = total = 0
    for club in clubs:
        refuse_negative("impact_count_negative", f"club {club.impact_club!r}",
                        club.impact_squad, club.impact_called_up,
                        club.impact_goalkeepers_called,
                        club.impact_goalkeepers_squad)
        _impact_bad(club.impact_called_up > club.impact_squad,
                    "impact_called_exceeds_squad",
                    f"club {club.impact_club!r} calls up more than its squad")
        share = basis_points_of(club.impact_called_up, club.impact_squad)
        total += club.impact_called_up
        verdict = (
            "no_goalkeeper_left"
            if club.impact_goalkeepers_squad
            and club.impact_goalkeepers_called >= club.impact_goalkeepers_squad
            else "over_share_cap" if share > share_cap_bp
            else "absorbable")
        over += verdict != "absorbable"
        lines.append(ImpactLine(club.impact_club,
                                club.impact_squad - club.impact_called_up,
                                share, verdict))
    lines.sort(key=lambda line: -line.impact_line_share_bp)
    return ImpactBoard(tuple(lines), over, total)
