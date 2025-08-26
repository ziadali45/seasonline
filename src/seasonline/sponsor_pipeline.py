"""Sponsor renewal pipeline by declared stage.

Renewals move through declared stages with values; the board
weights pipeline value by declared stage probability and
names value at risk in the final stage before expiry.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _pipe_bad
from seasonline.money import percent_cents

__all__ = ("PipelineBoard", "PipelineDeal", "pipeline_board")

STAGE_PROBABILITY_BP = {"prospect": 1000, "qualified": 3000,
                        "proposal": 5000, "negotiation": 7500,
                        "verbal": 9000}


class PipelineDeal(NamedTuple):
    """One sponsor deal in the renewal pipeline."""

    pipe_sponsor: str
    pipe_stage: str
    pipe_value_cents: int
    pipe_months_to_expiry: int


class PipelineBoard(NamedTuple):
    """Weighted pipeline value and at-risk value."""

    pipe_deals: int
    pipe_gross_cents: int
    pipe_weighted_cents: int
    pipe_at_risk_cents: int
    pipe_verdict: str


def pipeline_board(deals: Sequence[PipelineDeal], *,
                   risk_window_months: int = 3) -> PipelineBoard:
    """Stage-weighted renewal pipeline value."""
    refuse_empty(deals, "pipeline_no_deals",
                 "no sponsor deals declared")
    gross = weighted = at_risk = 0
    for deal in deals:
        _pipe_bad(deal.pipe_stage not in STAGE_PROBABILITY_BP,
                  "pipeline_stage_unknown",
                  f"stage {deal.pipe_stage!r} is not declared")
        refuse_negative("pipeline_count_negative",
                        f"sponsor {deal.pipe_sponsor!r}",
                        deal.pipe_value_cents, deal.pipe_months_to_expiry)
        gross += deal.pipe_value_cents
        weighted += percent_cents(
            deal.pipe_value_cents, STAGE_PROBABILITY_BP[deal.pipe_stage])
        if deal.pipe_months_to_expiry <= risk_window_months:
            at_risk += deal.pipe_value_cents
    verdict = ("value_at_risk" if at_risk else "pipeline_healthy")
    return PipelineBoard(len(deals), gross, weighted, at_risk, verdict)
