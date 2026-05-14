"""Cash reserve against monthly obligations.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "ReservecoverBoard",
    "ReservecoverLine",
    "ReservecoverRow",
    "ReservecoverSummary",
    "reservecover_board",
    "reservecover_summary",
)

(ReservecoverRow, ReservecoverLine, ReservecoverBoard,
 ReservecoverSummary, reservecover_board,
 reservecover_summary) = declare_board(
    "reservecover", "Reservecover", declared="obligation_cents",
    achieved="reserved_cents", diff="gap_cents",
    verdicts=('reservecover_empty',
              'reservecover_thin', 'reservecover_buffered'),
    floor_bp=9000, module=__name__)
