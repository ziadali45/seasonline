"""Historical title race conversion by era.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "TitleraceBoard",
    "TitleraceLine",
    "TitleraceRow",
    "TitleraceSummary",
    "titlerace_board",
    "titlerace_summary",
)

(TitleraceRow, TitleraceLine, TitleraceBoard,
 TitleraceSummary, titlerace_board,
 titlerace_summary) = declare_board(
    "titlerace", "Titlerace", declared="contenders",
    achieved="champions", diff="shortfall",
    verdicts=('titlerace_absent',
              'titlerace_fading', 'titlerace_converting'),
    floor_bp=3000, module=__name__, end_to_end=True)
