"""European qualification conversion by era.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "EuroqualBoard",
    "EuroqualLine",
    "EuroqualRow",
    "EuroqualSummary",
    "euroqual_board",
    "euroqual_summary",
)

(EuroqualRow, EuroqualLine, EuroqualBoard,
 EuroqualSummary, euroqual_board,
 euroqual_summary) = declare_board(
    "euroqual", "Euroqual", declared="entrants",
    achieved="qualified", diff="shortfall",
    verdicts=('euroqual_absent',
              'euroqual_narrow', 'euroqual_regular'),
    floor_bp=4000, module=__name__, end_to_end=True)
