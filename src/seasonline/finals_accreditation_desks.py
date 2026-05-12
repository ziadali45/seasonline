"""Finals accreditation desk fill by zone.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "AccreditationfillBoard",
    "AccreditationfillLine",
    "AccreditationfillRow",
    "AccreditationfillSummary",
    "accreditationfill_board",
    "accreditationfill_summary",
)

(AccreditationfillRow, AccreditationfillLine, AccreditationfillBoard,
 AccreditationfillSummary, accreditationfill_board,
 accreditationfill_summary) = declare_board(
    "accreditationfill", "Accreditationfill", declared="desks",
    achieved="staffed", diff="spare",
    verdicts=('accreditationfill_empty',
              'accreditationfill_thin', 'accreditationfill_covered'),
    floor_bp=9000, module=__name__, binding_by_rate=True)
