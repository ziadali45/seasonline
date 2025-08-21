"""Academy loan development: minutes at the loan club.

A development loan succeeds on minutes played at the right
level; declared loan spells are judged against a minutes
floor and a level floor together, so bench time at a higher
level does not read as development.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("LoanBoard", "LoanLine", "LoanSpell", "loan_board")


class LoanSpell(NamedTuple):
    """One academy player's declared loan spell."""

    loan_player: str
    loan_club: str
    loan_level: int
    loan_minutes: int
    loan_appearances: int
    loan_weeks: int


class LoanLine(NamedTuple):
    """Development verdict for one loan spell."""

    loan_line_player: str
    loan_line_minutes_per_week_bp: int
    loan_line_verdict: str


class LoanBoard(NamedTuple):
    """All spells with below-floor count."""

    loan_lines: tuple[LoanLine, ...]
    loan_below_floor: int


def loan_board(spells: Sequence[LoanSpell], *, min_level: int,
               min_minutes_per_week: int = 45) -> LoanBoard:
    """Loan minutes and level against declared floors."""
    refuse_empty(spells, "loan_no_spells", "no loan spells declared")
    lines: list[LoanLine] = []
    below = 0
    for spell in spells:
        refuse_negative("loan_count_negative",
                        f"player {spell.loan_player!r}",
                        spell.loan_level, spell.loan_minutes,
                        spell.loan_appearances, spell.loan_weeks)
        per_week_bp = (basis_points_of(spell.loan_minutes,
                                       spell.loan_weeks * 100)
                       if spell.loan_weeks else 0)
        verdict = ("level_too_low" if spell.loan_level < min_level
                   else "minutes_below_floor"
                   if per_week_bp < min_minutes_per_week * 100
                   else "developing")
        below += verdict != "developing"
        lines.append(LoanLine(spell.loan_player, per_week_bp, verdict))
    lines.sort(key=lambda line: line.loan_line_minutes_per_week_bp)
    return LoanBoard(tuple(lines), below)
