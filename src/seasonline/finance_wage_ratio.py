"""Club wage bill against revenue by stream.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "WageratioBoard",
    "WageratioLine",
    "WageratioRow",
    "WageratioSummary",
    "wageratio_board",
    "wageratio_summary",
)

(WageratioRow, WageratioLine, WageratioBoard,
 WageratioSummary, wageratio_board,
 wageratio_summary) = declare_board(
    "wageratio", "Wageratio", declared="revenue_cents",
    achieved="wages_cents", diff="gap_cents",
    verdicts=('wageratio_unfunded',
              'wageratio_stretched', 'wageratio_balanced'),
    floor_bp=7000, module=__name__)
