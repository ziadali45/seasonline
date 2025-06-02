"""Shared season-board shape: header, counts, lines last."""

from typing import NamedTuple

from seasonline.board_shapes import (
    board_lines,
    lower_median,
    season_board,
    team_board,
    verdict_count,
)


class _ShapeRow(NamedTuple):
    shape_verdict: str


def test_season_board_orders_header_counts_lines() -> None:
    shape_board = season_board(7, "2026-09-01", clubs=2,
                               lines=[{"club": "Alpha"}, {"club": "Beta"}])
    assert list(shape_board) == ["season_id", "as_of", "clubs", "lines"]
    assert shape_board["season_id"] == 7 and shape_board["as_of"] == "2026-09-01"


def test_season_board_omits_span_and_summary_parts() -> None:
    shape_span = season_board(7, None, from_on="2026-09-01", to_on="2026-09-20",
                              lines=[])
    assert "as_of" not in shape_span and shape_span["lines"] == []
    shape_summary = season_board(7, "2026-09-01", ready=True)
    assert "lines" not in shape_summary and shape_summary["ready"] is True


def test_verdict_count_reads_prefixed_field() -> None:
    shape_rows = (_ShapeRow("dense"), _ShapeRow("clear"), _ShapeRow("dense"))
    assert verdict_count(shape_rows, "shape_verdict", "dense") == 2
    assert verdict_count(shape_rows, "shape_missing", "dense") == 0
    assert verdict_count("not rows", "shape_verdict", "dense") == 0


def test_lower_median_is_exact_and_empty_safe() -> None:
    assert lower_median([]) is None
    assert lower_median([9]) == 9
    assert lower_median([4, 1, 9, 2]) == 2
    assert lower_median([5, 1, 3]) == 3


def test_team_board_orders_team_season_as_of() -> None:
    shape_board = team_board(3, "Alpha", 7, "2026-09-01", squad=20)
    assert list(shape_board) == ["team_id", "team", "season_id", "as_of", "squad"]
    assert list(team_board(3, "Alpha", squad=20)) == ["team_id", "team", "squad"]


def test_board_lines_maps_attrs_and_callables() -> None:
    shape_rows = (_ShapeRow("dense"), _ShapeRow("clear"))
    assert board_lines(shape_rows, ("verdict", "shape_verdict"),
                       ("upper", lambda row: row.shape_verdict.upper())) == [
        {"verdict": "dense", "upper": "DENSE"},
        {"verdict": "clear", "upper": "CLEAR"}]
    assert board_lines("not rows", ("verdict", "shape_verdict")) == []
