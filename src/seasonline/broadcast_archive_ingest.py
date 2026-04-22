"""Broadcast archive ingest completion by season.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('IngestrateRow', 'IngestrateLine', 'IngestrateBoard', 'IngestrateSummary', 'ingestrate_board', 'ingestrate_summary')

_declared = declare_board(
    "ingestrate", "Ingestrate", declared="matches", achieved="ingested",
    diff="shortfall", verdicts=('ingestrate_unstarted', 'ingestrate_backlogged', 'ingestrate_archived'), floor_bp=9000, module=__name__, end_to_end=True)
IngestrateRow = _declared.row
IngestrateLine = _declared.line
IngestrateBoard = _declared.board
IngestrateSummary = _declared.summary
ingestrate_board = _declared.board_fn
ingestrate_summary = _declared.summary_fn
