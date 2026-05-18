"""Stadium move completion by project phase.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "GroundmoveBoard",
    "GroundmoveLine",
    "GroundmoveRow",
    "GroundmoveSummary",
    "groundmove_board",
    "groundmove_summary",
)

(GroundmoveRow, GroundmoveLine, GroundmoveBoard,
 GroundmoveSummary, groundmove_board,
 groundmove_summary) = declare_board(
    "groundmove", "Groundmove", declared="milestones",
    achieved="completed", diff="shortfall",
    verdicts=('groundmove_stalled',
              'groundmove_dragging', 'groundmove_moving'),
    floor_bp=8000, module=__name__, end_to_end=True)
