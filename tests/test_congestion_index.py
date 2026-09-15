"""Congestion: densest windows, short rests, fairness spread."""

import pytest

from seasonline.congestion_index import (
    congestion_report,
    densest_window,
    rest_days,
    team_congestion,
)
from seasonline.errors import RefusalError


def test_densest_window_exact() -> None:
    days = (0, 3, 6, 9, 20, 27, 34)
    assert densest_window(days, span_days=14) == (4, 0)
    assert densest_window(days, span_days=7) == (3, 0)
    assert densest_window((5,), span_days=14) == (1, 5)
    with pytest.raises(RefusalError) as caught:
        densest_window(days, span_days=0)
    assert caught.value.code == "congestion_span"


def test_rest_days_and_team_score() -> None:
    days = (0, 3, 6, 9, 20)
    assert rest_days(days) == (3, 3, 3, 11)
    row = team_congestion(7, days)
    assert row.densest_count == 4
    assert row.shortest_rest_days == 3
    assert row.short_rests == 3
    assert row.score == 4 * 100 + 3 * 25


def test_report_spread_names_extremes() -> None:
    report = congestion_report({
        1: (0, 3, 6, 9, 12),
        2: (0, 7, 14, 21, 28),
    })
    assert report["most_congested"] == 1
    assert report["least_congested"] == 2
    assert report["spread"] > 0
    with pytest.raises(RefusalError):
        congestion_report({})
    with pytest.raises(RefusalError):
        team_congestion(1, ())
