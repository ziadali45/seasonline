"""Broadcast archive ingest completion by season.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "IngestrateBoard",
    "IngestrateLine",
    "IngestrateRow",
    "IngestrateSummary",
    "ingestrate_board",
    "ingestrate_summary",
)

(IngestrateRow, IngestrateLine, IngestrateBoard,
 IngestrateSummary, ingestrate_board,
 ingestrate_summary) = declare_board(
    "ingestrate", "Ingestrate", declared="matches",
    achieved="ingested", diff="shortfall",
    verdicts=('ingestrate_unstarted',
              'ingestrate_backlogged', 'ingestrate_archived'),
    floor_bp=9000, module=__name__, end_to_end=True)
