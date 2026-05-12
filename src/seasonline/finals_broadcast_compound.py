"""Finals broadcast compound space fit.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "CompoundfitBoard",
    "CompoundfitLine",
    "CompoundfitRow",
    "CompoundfitSummary",
    "compoundfit_board",
    "compoundfit_summary",
)

(CompoundfitRow, CompoundfitLine, CompoundfitBoard,
 CompoundfitSummary, compoundfit_board,
 compoundfit_summary) = declare_board(
    "compoundfit", "Compoundfit", declared="slots",
    achieved="occupied", diff="spare",
    verdicts=('compoundfit_empty',
              'compoundfit_cramped', 'compoundfit_fitted'),
    floor_bp=8500, module=__name__, binding_by_rate=True)
