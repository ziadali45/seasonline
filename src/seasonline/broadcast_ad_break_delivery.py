"""Advert break delivery against booked spots.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "AdbreakfillBoard",
    "AdbreakfillLine",
    "AdbreakfillRow",
    "AdbreakfillSummary",
    "adbreakfill_board",
    "adbreakfill_summary",
)

(AdbreakfillRow, AdbreakfillLine, AdbreakfillBoard,
 AdbreakfillSummary, adbreakfill_board,
 adbreakfill_summary) = declare_board(
    "adbreakfill", "Adbreakfill", declared="spots",
    achieved="delivered", diff="spare",
    verdicts=('adbreakfill_empty',
              'adbreakfill_short', 'adbreakfill_delivered'),
    floor_bp=9500, module=__name__, binding_by_rate=True)
