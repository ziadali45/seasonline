"""Finals steward post fill by sector.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "PostfillBoard",
    "PostfillLine",
    "PostfillRow",
    "PostfillSummary",
    "postfill_board",
    "postfill_summary",
)

(PostfillRow, PostfillLine, PostfillBoard,
 PostfillSummary, postfill_board,
 postfill_summary) = declare_board(
    "postfill", "Postfill", declared="posts",
    achieved="stewards", diff="spare",
    verdicts=('postfill_unmanned',
              'postfill_thin', 'postfill_covered'),
    floor_bp=9000, module=__name__, binding_by_rate=True)
