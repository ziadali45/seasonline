"""Weather graphics accuracy by feed.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "WeathergraphicsBoard",
    "WeathergraphicsLine",
    "WeathergraphicsRow",
    "WeathergraphicsSummary",
    "weathergraphics_board",
    "weathergraphics_summary",
)

(WeathergraphicsRow, WeathergraphicsLine, WeathergraphicsBoard,
 WeathergraphicsSummary, weathergraphics_board,
 weathergraphics_summary) = declare_board(
    "weathergraphics", "Weathergraphics", declared="graphics",
    achieved="correct", diff="failed",
    verdicts=('weathergraphics_blank',
              'weathergraphics_erring', 'weathergraphics_exact'),
    floor_bp=9500, module=__name__)
