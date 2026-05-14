"""Academy cost recovery by age group.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "AcademycostBoard",
    "AcademycostLine",
    "AcademycostRow",
    "AcademycostSummary",
    "academycost_board",
    "academycost_summary",
)

(AcademycostRow, AcademycostLine, AcademycostBoard,
 AcademycostSummary, academycost_board,
 academycost_summary) = declare_board(
    "academycost", "Academycost", declared="cost_cents",
    achieved="recovered_cents", diff="gap_cents",
    verdicts=('academycost_unfunded',
              'academycost_subsidised', 'academycost_recovering'),
    floor_bp=6000, module=__name__)
