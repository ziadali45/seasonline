"""Sponsor renewal pipeline board."""

from seasonline.errors import InputError
from seasonline.sponsor_pipeline import PipelineDeal, pipeline_board
from tests.factories import assert_refusals


def test_pipeline_weighted_value_and_risk() -> None:
    board = pipeline_board([
        PipelineDeal("First Bank", "negotiation", 4000000, 2),
        PipelineDeal("Air Example", "proposal", 2000000, 8),
        PipelineDeal("Shop Group", "prospect", 1000000, 12),
    ])
    assert board.pipe_gross_cents == 7000000
    assert board.pipe_weighted_cents == 3000000 + 1000000 + 100000
    assert board.pipe_at_risk_cents == 4000000
    assert board.pipe_verdict == "value_at_risk"


def test_pipeline_healthy_and_refusals() -> None:
    board = pipeline_board([PipelineDeal("First", "verbal", 1000000, 9)])
    assert board.pipe_weighted_cents == 900000
    assert board.pipe_verdict == "pipeline_healthy"
    assert_refusals([
        ("pipeline_no_deals", lambda: pipeline_board([])),
        ("pipeline_stage_unknown",
         lambda: pipeline_board([PipelineDeal("X", "closing", 1, 1)])),
        ("pipeline_count_negative",
         lambda: pipeline_board([PipelineDeal("X", "verbal", -1, 1)])),
    ], InputError)
