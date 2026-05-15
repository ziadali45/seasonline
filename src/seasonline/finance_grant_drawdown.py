"""Grant drawdown against award by programme.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "GrantdrawBoard",
    "GrantdrawLine",
    "GrantdrawRow",
    "GrantdrawSummary",
    "grantdraw_board",
    "grantdraw_summary",
)

(GrantdrawRow, GrantdrawLine, GrantdrawBoard,
 GrantdrawSummary, grantdraw_board,
 grantdraw_summary) = declare_board(
    "grantdraw", "Grantdraw", declared="awarded_cents",
    achieved="drawn_cents", diff="gap_cents",
    verdicts=('grantdraw_undrawn',
              'grantdraw_slow', 'grantdraw_flowing'),
    floor_bp=8000, module=__name__)
