"""Finals medical post fill by zone.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "MedicfillBoard",
    "MedicfillLine",
    "MedicfillRow",
    "MedicfillSummary",
    "medicfill_board",
    "medicfill_summary",
)

(MedicfillRow, MedicfillLine, MedicfillBoard,
 MedicfillSummary, medicfill_board,
 medicfill_summary) = declare_board(
    "medicfill", "Medicfill", declared="posts",
    achieved="medics", diff="spare",
    verdicts=('medicfill_unmanned',
              'medicfill_thin', 'medicfill_covered'),
    floor_bp=9500, module=__name__, binding_by_rate=True)
